using ColomboCommons.World;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace ColomboCommons.Tests;

public class ProjectionTests(WebApplicationFactory<Program> factory) : IClassFixture<WebApplicationFactory<Program>>
{
    /// <summary>The Python pipeline placed the landmarks; the server must agree with it,
    /// or buildings would drift away from the streets.</summary>
    [Fact]
    public void Agrees_with_the_map_pipeline()
    {
        var world = factory.Services.GetRequiredService<WorldMap>();
        Assert.All(world.Places, place =>
        {
            var ground = world.Projection.ToGround(place.Lat, place.Lon);
            var (x, y) = ground.ToWorld();
            Assert.Equal(place.East, ground.East, tolerance: 0.2);
            Assert.Equal(place.North, ground.North, tolerance: 0.2);
            Assert.Equal(place.X, x, tolerance: 0.2);
            Assert.Equal(place.Y, y, tolerance: 0.2);
        });
    }
}
