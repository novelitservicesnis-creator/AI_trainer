using Microsoft.EntityFrameworkCore;
using PersonalAI.Core.Models;

namespace PersonalAI.Core;

public class MasterEntities(DbContextOptions<MasterEntities> options) : DbContext(options)
{
    public DbSet<Project> Projects => Set<Project>();
    public DbSet<ErrorLog> ErrorLogs => Set<ErrorLog>();
    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<Project>().Property(p => p.Name).UseCollation("NOCASE");
        model.Entity<Project>().HasIndex(p => p.Name).IsUnique();
        model.Entity<Project>().HasIndex(p => p.Root).IsUnique();
        model.Entity<ErrorLog>().HasIndex(e => e.CreatedDate);
    }
}
