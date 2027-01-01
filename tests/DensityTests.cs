using System.Globalization;
using System.Net;
using System.Text.Json;
using System.Text.RegularExpressions;
using ColomboFolk.Studio;
using ColomboFolk.World;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;

namespace ColomboFolk.Tests;

/// <summary>Works in a folder of its own, with one plot that has two parcels: one at the map origin, one 4 km east of it.</summary>
public sealed class DensityTests : IClassFixture<WebApplicationFactory<Program>>, IDisposable
{
    private const string Origin = "6.928800 79.856100";
    private readonly DirectoryInfo _folder = Directory.CreateTempSubdirectory("density");
    private readonly WebApplicationFactory<Program> _app;
    private readonly HttpClient _client;

    public DensityTests(WebApplicationFactory<Program> factory)
    {
        File.WriteAllText(InFolder("land.json"), """
            {"originE": 373623, "originN": 766037, "labels": {}, "suggested": [],
             "plots": [{"id": "0e-0n", "at": [0, 0], "area": 5000, "outline": [[[0, 0], [100, 0], [100, 50], [0, 50]]], "fronts": [], "kept": [], "district": null, "cut": null,
                        "parcels": [[[-5, -5], [5, -5], [5, 5], [-5, 5]], [[3995, -5], [4005, -5], [4005, 5], [3995, 5]]]}]}
            """);
        _app = factory.WithWebHostBuilder(host => host.UseSetting("Studio:Hotspots", InFolder("hotspots.json"))
            .UseSetting("Studio:Districts", InFolder("districts.json")).UseSetting("Studio:Land", InFolder("land.json")));
        _client = _app.CreateClient();
    }

    public void Dispose()
    {
        _app.Dispose();
        _folder.Delete(recursive: true);
    }

    private string InFolder(string name) => Path.Combine(_folder.FullName, name);
    private List<Hotspot> Saved => JsonSerializer.Deserialize<List<Hotspot>>(File.ReadAllText(InFolder("hotspots.json")), JsonSerializerOptions.Web)!;

    private static FormUrlEncodedContent Form(string name = "Galle Face", string at = Origin, string spread = "300", string peak = "80") =>
        new(new Dictionary<string, string> { ["name"] = name, ["at"] = at, ["spread"] = spread, ["peak"] = peak });

    [Fact]
    public async Task A_hotspot_is_saved_and_drawn_on_the_map()
    {
        var response = await _client.PostAsync("/studio/density", Form());
        Assert.Equal("/studio/density/galle-face", response.RequestMessage!.RequestUri!.AbsolutePath);

        var saved = Assert.Single(Saved);
        Assert.Equal(("galle-face", "Galle Face", 300.0, .8), (saved.Slug, saved.Name, saved.Spread, saved.Peak));
        Assert.Equal([6.9288, 79.8561], saved.At);

        var page = await _client.GetStringAsync("/studio/density");
        Assert.Matches("<circle data-slug=\"galle-face\" cx=\"[-\\d.]+\" cy=\"[-\\d.]+\" r=\"900\" opacity=\"0.8\"/>", page);
        Assert.Matches("<a class=\"name\" href=\"/studio/density/galle-face\".*?>Galle Face</text>", page);
        Assert.Contains("80% in the middle, spread 300 m", page);
    }

    [Fact]
    public async Task A_hotspot_can_be_changed_and_deleted_and_keeps_its_address()
    {
        await _client.PostAsync("/studio/density", Form());
        await _client.PostAsync("/studio/density", Form(name: "Pettah"));
        await _client.PostAsync("/studio/density/galle-face", Form(name: "Galle Face Green", spread: "450.5", peak: "62.5"));
        Assert.Equal(["galle-face", "pettah"], Saved.Select(h => h.Slug));
        Assert.Equal(("Galle Face Green", 450.5, .625), (Saved[0].Name, Saved[0].Spread, Saved[0].Peak));

        var response = await _client.PostAsync("/studio/density/galle-face/delete", null);
        Assert.Equal("/studio/density", response.RequestMessage!.RequestUri!.AbsolutePath);
        Assert.Equal("pettah", Assert.Single(Saved).Slug);
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync("/studio/density/galle-face")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _client.PostAsync("/studio/density/galle-face", Form())).StatusCode);
    }

    [Theory]
    [InlineData("", Origin, "300", "80", "Give it a name")]
    [InlineData("New", Origin, "300", "80", "already a hotspot")]
    [InlineData("Galle Face", "", "300", "80", "Tap the map")]
    [InlineData("Galle Face", "nonsense", "300", "80", "Tap the map")]
    [InlineData("Galle Face", "51.5 -0.1", "300", "80", "on the map")]
    [InlineData("Galle Face", Origin, "5", "80", "10 to 3,000")]
    [InlineData("Galle Face", Origin, "NaN", "80", "10 to 3,000")]
    [InlineData("Galle Face", Origin, "300", "101", "1 to 100%")]
    [InlineData("Galle Face", Origin, "300", "", "1 to 100%")]
    public async Task What_is_wrong_is_said_and_what_was_typed_is_kept(string name, string at, string spread, string peak, string problem)
    {
        var response = await _client.PostAsync("/studio/density", Form(name, at, spread, peak));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        var page = WebUtility.HtmlDecode(await response.Content.ReadAsStringAsync());
        Assert.Contains(problem, page);
        Assert.Contains($"name=\"spread\" type=\"number\" min=\"10\" max=\"3000\" step=\"any\" value=\"{spread}\"", page);
        Assert.False(File.Exists(InFolder("hotspots.json")));
    }

    [Fact]
    public async Task A_name_can_be_used_once()
    {
        await _client.PostAsync("/studio/density", Form());
        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await _client.PostAsync("/studio/density", Form(spread: "500"))).StatusCode);
        Assert.Equal(300, Assert.Single(Saved).Spread);
    }

    [Theory]
    [InlineData("old-parliament", "Old Parliament")]
    [InlineData("galle-face-hotel", "Galle Face Hotel")]
    public async Task A_hotspot_can_start_at_a_landmark_or_a_building(string slug, string name)
    {
        Assert.Contains($"/studio/density/new?from={slug}", await _client.GetStringAsync("/studio/density/new"));
        var form = await _client.GetStringAsync($"/studio/density/new?from={slug}");
        Assert.Contains($"name=\"name\" value=\"{name}\"", form);
        Assert.Matches("name=\"at\" value=\"6\\.\\d{6} 79\\.\\d{6}\"", form);

        await _client.PostAsync("/studio/density", Form(name));
        Assert.DoesNotContain($"from={slug}", await _client.GetStringAsync("/studio/density/new"));
    }

    [Fact]
    public async Task The_list_says_how_many_parcels_start_with_a_building()
    {
        Assert.Contains("No hotspots yet.", await _client.GetStringAsync("/studio/density"));
        await _client.PostAsync("/studio/density", Form(peak: "100"));
        Assert.Contains("About 1 of the 2 parcels start with a building.", await _client.GetStringAsync("/studio/density"));
    }

    [Fact]
    public void The_chance_falls_off_as_a_normal_distribution_and_hotspots_add_up_without_ever_being_certain()
    {
        var hotspot = new Hotspot("a", "A", [0, 0], 200, .8);
        Assert.Equal(.8, hotspot.ChanceAt(0), 6);
        Assert.Equal(.8 * .606531, hotspot.ChanceAt(200), 6);
        Assert.Equal(.8 * .135335, hotspot.ChanceAt(400), 6);

        (Hotspot, Ground) here = (hotspot, new(0, 0)), east = (hotspot, new(200, 0));
        Assert.Equal(0, HotspotStore.ChanceAt([], new(0, 0)));
        Assert.Equal(.8 * .606531, HotspotStore.ChanceAt([here], new(0, -200)), 6);
        Assert.Equal(1 - .2 * (1 - .8 * .606531), HotspotStore.ChanceAt([here, east], new(0, 0)), 6);
    }

    [Fact]
    public async Task What_is_drawn_falls_off_like_the_chance()
    {
        var page = await _client.GetStringAsync("/studio/density");
        var stops = Regex.Matches(page, "<stop offset=\"([\\d.]+)\" stop-opacity=\"([\\d.]+)\"/>").Select(m => m.Groups.Values.Skip(1).Select(v => double.Parse(v.Value, CultureInfo.InvariantCulture)).ToArray()).ToList();
        Assert.Equal((0, 1, 1, 0), (stops[0][0], stops[0][1], stops[^1][0], stops[^1][1]));
        Assert.All(stops[..^1], s => Assert.Equal(Math.Exp(-Math.Pow(s[0] * Hotspot.Reach, 2) / 2), s[1], tolerance: .001));
    }

    [Fact]
    public async Task Each_section_opens_its_own_things_from_the_map()
    {
        await _client.PostAsync("/studio/density", Form());
        var (land, density) = (await _client.GetStringAsync("/studio/land"), await _client.GetStringAsync("/studio/density"));
        Assert.Contains("href=\"/studio/land/plots/\" colours", land);
        Assert.Contains("href=\"\" colours", density);
        Assert.Contains("value=\"density\">", land);
        Assert.Contains("value=\"density\" checked>", density);
        Assert.DoesNotContain("class=\"name\" href=\"/studio/density", land);
        Assert.Contains("data-slug=\"galle-face\"", land);      // drawn when its box is ticked
    }

    [Fact]
    public async Task Htmx_gets_only_the_panel()
    {
        using var request = new HttpRequestMessage(HttpMethod.Get, "/studio/density/new") { Headers = { { "HX-Request-Type", "partial" } } };
        var panel = await (await _client.SendAsync(request)).Content.ReadAsStringAsync();
        Assert.Contains("<hotspot-circle slug=\"\" reach=\"3\">", panel);
        Assert.DoesNotContain("<city-map", panel);
    }

    [Fact]
    public async Task Every_component_of_the_page_exists()
    {
        var main = await _client.GetStringAsync("/js/studio/main.js");
        foreach (var name in Regex.Matches(await _client.GetStringAsync("/studio/density/new"), "<([a-z]+-[a-z]+)[ >]").Select(m => m.Groups[1].Value).Distinct())
            Assert.Contains($"\"./{name}.js\"", main);
    }
}
