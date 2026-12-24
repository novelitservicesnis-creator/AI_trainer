using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Security.Cryptography;

public static class Analyzer
{
    static int Line(SyntaxNode node) => node.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
    static int End(SyntaxNode node) => node.GetLocation().GetLineSpan().EndLinePosition.Line + 1;
    static string Clean(SyntaxNode node)
    {
        var value = Regex.Replace(node.ToString(),@"\s+"," ");
        return value[..Math.Min(value.Length,180)];
    }
    static IEnumerable<AttributeSyntax> Attributes(MemberDeclarationSyntax m) => m.AttributeLists.SelectMany(a=>a.Attributes);
    static string Route(AttributeSyntax? a)
    {
        var text = a?.ArgumentList?.Arguments.FirstOrDefault()?.Expression as LiteralExpressionSyntax;
        return text?.Token.ValueText ?? "";
    }

    public static Dictionary<string,object> Analyze(string root,JsonElement paths,CancellationToken token)
    {
        var trees = new List<SyntaxTree>();
        var changed = new HashSet<string>();
        foreach(var entry in paths.EnumerateArray())
        {
            token.ThrowIfCancellationRequested();
            var rel = entry[0].GetString()!;
            var path = Path.GetFullPath(Path.Combine(root,rel));
            if(!path.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
                throw new ApplicationException("Invalid relative file.");
            var bytes = File.ReadAllBytes(path);
            if(Convert.ToHexStringLower(SHA256.HashData(bytes))!=entry[1].GetString()) throw new ApplicationException("Source changed during scan. Retry.");
            using var stream = new MemoryStream(bytes);
            trees.Add(CSharpSyntaxTree.ParseText(Microsoft.CodeAnalysis.Text.SourceText.From(stream),path:rel,cancellationToken:token));
            if(entry[2].GetBoolean()) changed.Add(rel);
        }
        var references = new[]{typeof(object),typeof(Enumerable),typeof(Task),typeof(Microsoft.AspNetCore.Mvc.ControllerBase)}
            .Select(t=>MetadataReference.CreateFromFile(t.Assembly.Location));
        var compilation = CSharpCompilation.Create("Discovery",trees,references);
        var implementations = new Dictionary<ISymbol,List<IMethodSymbol>>(SymbolEqualityComparer.Default);
        foreach (var tree in trees)
        {
            var semantic = compilation.GetSemanticModel(tree);
            foreach(var cls in tree.GetRoot(token).DescendantNodes().OfType<TypeDeclarationSyntax>().Where(c=>c.BaseList!=null))
            {
                if(semantic.GetDeclaredSymbol(cls,token) is not INamedTypeSymbol type || type.TypeKind==TypeKind.Interface) continue;
                foreach(var contract in type.AllInterfaces.SelectMany(i=>i.GetMembers()).OfType<IMethodSymbol>())
                {
                    if(type.FindImplementationForInterfaceMember(contract) is not IMethodSymbol impl) continue;
                    if(!implementations.TryGetValue(contract.OriginalDefinition,out var list))
                        implementations[contract.OriginalDefinition]=list=[];
                    list.Add(impl);
                }
            }
        }
        var output = new Dictionary<string,object>();
        foreach(var tree in trees.Where(t=>changed.Contains(t.FilePath)))
        {
            var model = compilation.GetSemanticModel(tree);
            var nodes = tree.GetRoot(token).DescendantNodes().ToList();
            var types = nodes.OfType<TypeDeclarationSyntax>().Select(t=>new {
                name=t.Identifier.ValueText,kind=t.Kind().ToString(),line=Line(t),end=End(t),
                bases=t.BaseList?.Types.Select(b=>b.Type.ToString()),
                fields=t.Members.OfType<PropertyDeclarationSyntax>().Select(p=>p.Identifier.ValueText)
            }).ToArray();
            var methods = new List<object>();
            var endpoints = new List<object>();
            var rules = new List<object>();
            foreach(var m in nodes.OfType<BaseMethodDeclarationSyntax>())
            {
                token.ThrowIfCancellationRequested();
                var owner=(m.Parent as TypeDeclarationSyntax)?.Identifier.ValueText ?? "";
                var name = m is MethodDeclarationSyntax method ? method.Identifier.ValueText : owner;
                var links = new HashSet<string>();
                var sites = new List<object>();
                var calls = m.DescendantNodes().OfType<InvocationExpressionSyntax>().Select(call=>
                {
                    var target = model.GetSymbolInfo(call,token).Symbol as IMethodSymbol;
                    if(target != null)
                    {
                        var resolved = implementations.GetValueOrDefault(target.OriginalDefinition) ?? [target];
                        foreach(var candidate in resolved)
                            if(candidate.OriginalDefinition.DeclaringSyntaxReferences.FirstOrDefault() is {} declaration)
                            {
                                var id=declaration.SyntaxTree.FilePath+"#"+candidate.OriginalDefinition.ToDisplayString();
                                links.Add(id);
                                sites.Add(new { line=Line(call),symbol=id,contract=target.OriginalDefinition.ToDisplayString(),
                                    dispatch=target.ContainingType?.TypeKind==TypeKind.Interface ? "interface" : "direct" });
                            }
                    }
                    return target == null ? call.Expression switch {
                        MemberAccessExpressionSyntax access => access.Name.Identifier.ValueText,
                        IdentifierNameSyntax id => id.Identifier.ValueText, _=>null }
                        : target.ContainingType?.Name+"."+target.Name;
                }).OfType<string>().Distinct().ToArray();
                var dbRefs=m.DescendantNodes().OfType<MemberAccessExpressionSyntax>()
                    .Where(n=>Regex.IsMatch(n.Expression.ToString(),@"^(this\.)?_?(dataContext|context|db|dbContext|entities)$",RegexOptions.IgnoreCase))
                    .Select(n=>n.Name.Identifier.ValueText).Distinct().ToArray();
                methods.Add(new {owner,name,line=Line(m),end=End(m),calls,dbRefs,links,sites,
                    implemented=m.Body!=null || m.ExpressionBody!=null,
                    returnType=(m as MethodDeclarationSyntax)?.ReturnType.ToString(),
                    operations=calls.Select(c=>c.Split('.').Last()).Where(c=>Regex.IsMatch(c,@"^(SaveChanges|Add|Update|Remove|Delete|Execute|Where|Include|First|Single|Any|ToList|AsNoTracking|Find)")).Distinct(),
                    parameters=m.ParameterList.Parameters.Select(p=>p.Type+" "+p.Identifier.ValueText),
                    symbol=model.GetDeclaredSymbol(m,token)?.ToDisplayString()});
                foreach(var a in Attributes(m).Where(a=>a.Name.ToString().StartsWith("Http")))
                {
                    var prefix=Route(Attributes((MemberDeclarationSyntax)m.Parent!).FirstOrDefault(a=>a.Name.ToString()=="Route"));
                    var suffix=Route(a);
                    var route=(suffix.StartsWith("~/") ? suffix[2..] : suffix.StartsWith('/') ? suffix : prefix.TrimEnd('/')+"/"+suffix).Trim('/')
                        .Replace("[controller]",Regex.Replace(owner,"Controller$","")).Replace("[action]",name);
                    endpoints.Add(new {owner,name,line=Line(a),verb=a.Name.ToString()[4..],route});
                }
                foreach(var test in m.DescendantNodes().OfType<IfStatementSyntax>())
                {
                    var action=test.Statement.DescendantNodesAndSelf().FirstOrDefault(n=>n is ReturnStatementSyntax or ThrowStatementSyntax);
                    if(action!=null && !test.Condition.ToString().Contains('"') && !test.Condition.DescendantTrivia().Any(t=>!t.IsKind(SyntaxKind.WhitespaceTrivia)))
                        rules.Add(new {owner,name,line=Line(test),condition=Clean(test.Condition),action=action.Kind().ToString()});
                }
            }
            var facts=new List<object>();
            foreach(var node in nodes)
            {
                string? kind=node switch {
                    CatchClauseSyntax=>"catch",ThrowStatementSyntax=>"throw",QueryExpressionSyntax=>"linq",
                    BaseTypeDeclarationSyntax t when t.BaseList?.Types.Any(b=>b.Type.ToString() is "BackgroundService" or "IHostedService")==true=>"worker",
                    InvocationExpressionSyntax call when call.Expression is MemberAccessExpressionSyntax member =>
                        member.Name.Identifier.ValueText switch {
                            "AddScoped" or "AddTransient" or "AddSingleton" or "AddHostedService" or "AddHttpClient"=>"registration",
                            "Entity" or "ToTable" or "HasKey" or "HasColumnName" or "HasForeignKey" or "HasOne" or "HasMany"=>"mapping",
                            "Where" or "Select" or "Include" or "AnyAsync" or "FirstOrDefaultAsync" or "GroupBy"=>"linq",
                            "Delay" or "AddOrUpdate" or "Schedule" or "ScheduleJob"=>"schedule",
                            _=>null},
                    LiteralExpressionSyntax lit when lit.IsKind(SyntaxKind.StringLiteralExpression) &&
                        Regex.IsMatch(lit.Token.ValueText,@"(?i)^\s*(SELECT|UPDATE|INSERT INTO|DELETE FROM|EXEC)\s")=>"sql",
                    _=>null};
                if(kind==null) continue;
                var target=node is InvocationExpressionSyntax inv && inv.Expression is MemberAccessExpressionSyntax ma ?
                    ma.Name.ToString() : (node as BaseTypeDeclarationSyntax)?.Identifier.ValueText;
                facts.Add(new {kind,line=Line(node),end=End(node),target});
            }
            output[tree.FilePath]=new {types,methods,endpoints,rules,facts,
                entities=nodes.OfType<GenericNameSyntax>().Where(n=>n.Identifier.ValueText=="DbSet").Select(n=>n.TypeArgumentList.Arguments.ToString()).Distinct(),
                dependencies=nodes.OfType<UsingDirectiveSyntax>().Select(u=>u.Name?.ToString()).Distinct()};
        }
        return output;
    }
}
