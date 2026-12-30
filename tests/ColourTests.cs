using System.Text.RegularExpressions;
using ColomboFolk.Rendering;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

namespace ColomboFolk.Tests;

public class ColourTests(WebApplicationFactory<Program> factory) : IClassFixture<WebApplicationFactory<Program>>
{
    private WebApplicationFactory<Program> With(string key, string value) =>
        factory.WithWebHostBuilder(host => host.UseSetting(key, value));

    [Fact]
    public async Task Every_colour_the_map_uses_is_in_the_page()
    {
        var client = factory.CreateClient();
        var page = await client.GetStringAsync("/");
        var styles = await client.GetStringAsync("/map/geography.svg") + await client.GetStringAsync("/css/map.css") + await client.GetStringAsync("/css/site.css");
        var used = Regex.Matches(styles, @"var\((--map-[a-z-]+)").Select(m => m.Groups[1].Value).Distinct().ToList();

        Assert.True(used.Count > 30);
        Assert.All(used, name => Assert.Contains(name + ":", page));
    }

    [Fact]
    public async Task Every_scheme_works_and_shifts_the_pictures()
    {
        var schemes = factory.Services.GetRequiredService<IOptions<ColourOptions>>().Value.Schemes;
        foreach (var (name, scheme) in schemes)
        {
            var page = await With("Map:Scheme", name).CreateClient().GetStringAsync("/");
            Assert.Contains($"--map-land:{scheme.Colours["land"]}", page);
            Assert.Contains($"--map-pictures:{scheme.Pictures.ToCss()}", page);
        }
    }

    [Theory]
    [InlineData("Map:Scheme", "nigth", "no scheme called 'nigth'")]
    [InlineData("Map:Schemes:golden:Colours:land", "#2b2f36", "too dark for daylight")]
    [InlineData("Map:Schemes:golden:Colours:see", "#3f9db0", "'see' is not a map colour")]
    [InlineData("Map:Schemes:golden:Colours:sea", "red;}", "not a colour")]
    [InlineData("Map:Schemes:golden:Pictures:Value", "0.4", "daylight")]
    public void A_bad_scheme_stops_the_app_from_starting(string key, string value, string message)
    {
        var error = Assert.ThrowsAny<Exception>(() => With(key, value).CreateClient());
        Assert.Contains(message, error.ToString());
    }
}
