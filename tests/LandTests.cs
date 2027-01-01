using System.Net;
using System.Text.Json;
using System.Text.RegularExpressions;
using ColomboFolk.Studio;
using ColomboFolk.World;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace ColomboFolk.Tests;

/// <summary>Works in a folder of its own with two plots, and a stand-in for the script that divides the
/// land: it puts every plot in the first district and gives each one parcel. The real one has its own
/// tests, scripts/test_land.py.</summary>
public sealed class LandTests : IClassFixture<WebApplicationFactory<Program>>, IDisposable
{
    private const string Corners = "6.9323 79.8430, 6.9343 79.8430, 6.9343 79.8450, 6.9323 79.8450";
    private const string Divide = """
        import json, sys
        plan, land = json.load(open(sys.argv[3])), json.load(open(sys.argv[5]))
        first = plan["districts"][0] if plan["districts"] else None
        land["labels"] = {d["slug"]: [0, 0] for d in plan["districts"]}
        for p in land["plots"]:
            p["district"] = first and first["slug"]
            p["parcels"] = [[[0, 0], [10, 0], [10, 25], [0, 25]]] if first and first["parcels"] and p["id"] not in plan["plots"] else []
        json.dump(land, open(sys.argv[5], "w"))
        """;
    private readonly DirectoryInfo _folder = Directory.CreateTempSubdirectory("land");
    private readonly WebApplicationFactory<Program> _app;
    private readonly HttpClient _client;

    public LandTests(WebApplicationFactory<Program> factory)
    {
        File.WriteAllText(InFolder("land.json"), """
            {"originE": 373623, "originN": 766037, "labels": {},
             "plots": [{"id": "0e-0n", "at": [0, 0], "area": 5000, "outline": [[[0, 0], [100, 0], [100, 50], [0, 50]]], "fronts": [], "kept": [], "district": null, "cut": null, "parcels": []},
                         {"id": "200e-0n", "at": [200, 0], "area": 5000, "outline": [[[200, 0], [300, 0], [300, 50], [200, 50]]], "fronts": [], "kept": [{"name": "Town Hall", "outline": [[200, 0], [220, 0], [220, 20]]}], "district": null, "cut": null, "parcels": []}],
             "suggested": [{"name": "Cinnamon Gardens", "outline": [[6.90, 79.86], [6.91, 79.86], [6.91, 79.87]]}]}
            """);
        _app = With(factory, Divide);
        _client = _app.CreateClient();
    }

    public void Dispose()
    {
        _app.Dispose();
        _folder.Delete(recursive: true);
    }

    private string InFolder(string name) => Path.Combine(_folder.FullName, name);

    private WebApplicationFactory<Program> With(WebApplicationFactory<Program> factory, string script)
    {
        var path = InFolder($"{Guid.NewGuid():N}.py");
        File.WriteAllText(path, script);
        return factory.WithWebHostBuilder(host => host.UseSetting("Studio:Districts", InFolder("districts.json")).UseSetting("Studio:Hotspots", InFolder("hotspots.json"))
            .UseSetting("Studio:Land", InFolder("land.json")).UseSetting("Studio:LandScript", path));
    }

    private static FormUrlEncodedContent Form(string then = "save", string name = "Cinnamon Gardens", string corners = Corners, string front = "32", string depth = "45", string about = "Green & quiet") =>
        new(new Dictionary<string, string> { ["name"] = name, ["about"] = about, ["corners"] = corners, ["front"] = front, ["depth"] = depth, ["then"] = then });

    private LandPlan Plan => _app.Services.GetRequiredService<LandOffice>().Plan;

    [Fact]
    public async Task A_district_is_kept_in_a_readable_file_and_named_on_the_map()
    {
        var response = await _client.PostAsync("/studio/land", Form());
        Assert.Equal("/studio/land/cinnamon-gardens", response.RequestMessage!.RequestUri!.AbsolutePath);

        var file = await File.ReadAllTextAsync(InFolder("districts.json"));
        Assert.Contains("\n  {\"slug\":\"cinnamon-gardens\",\"name\":\"Cinnamon Gardens\",\"about\":\"Green & quiet\",\"outline\":[[6.9323,79.843],", file);
        Assert.Contains("\"parcels\":null}\n", file);

        var page = await response.Content.ReadAsStringAsync();
        Assert.Matches("<a class=\"name\" href=\"/studio/land/cinnamon-gardens\".*?>Cinnamon Gardens</text>", page);
        Assert.Contains("2 plots, 1.0 hectares. Not divided into parcels.", page);
        Assert.Contains("name=\"corners\" value=\"6.932300 79.843000, ", page);
    }

    [Fact]
    public async Task A_district_shows_its_suburbs_and_what_they_are_known_for()
    {
        var response = await _client.PostAsync("/studio/land", Form(name: "Port District"));
        var page = WebUtility.HtmlDecode(await response.Content.ReadAsStringAsync());
        Assert.Contains("<dt>Lantern Point</dt><dd>The lighthouse and its signal mast.", page);
        Assert.DoesNotContain("<dt>Silk Row</dt>", page);
        Assert.Matches("<text class=\"suburb\".*?>Silk Row</text>", page);
        Assert.DoesNotContain("Kochchikade", page);
    }

    [Fact]
    public void Every_suburb_has_a_district_and_a_place_on_the_map()
    {
        var world = _app.Services.GetRequiredService<WorldMap>();
        var names = world.Suburbs.Select(s => s.Name).ToList();
        Assert.Equal(names.Count, names.Distinct().Count());
        Assert.All(world.Suburbs, s => Assert.False(string.IsNullOrWhiteSpace(s.KnownFor) || string.IsNullOrWhiteSpace(s.District), s.Name));
        Assert.All(world.Suburbs, s => Assert.True(s.East > world.Bounds[0] && s.East < world.Bounds[0] + world.Bounds[2]
            && -s.North > world.Bounds[1] && -s.North < world.Bounds[1] + world.Bounds[3], s.Name));
    }

    [Fact]
    public async Task A_long_description_is_kept_whole_or_refused_but_never_cut()
    {
        Assert.DoesNotContain("name=\"about\" rows=\"5\" maxlength", await _client.GetStringAsync("/studio/land/new"));
        var description = string.Concat(Enumerable.Repeat("Broad, tree-lined avenues. ", 70)).Trim();
        await _client.PostAsync("/studio/land", Form(about: description));
        Assert.Equal(description, Plan.Districts[0].About);

        var response = await _client.PostAsync("/studio/land/cinnamon-gardens", Form(about: new string('a', 2001)));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        var page = await response.Content.ReadAsStringAsync();
        Assert.Contains("this is 2,001", page);
        Assert.Contains(new string('a', 2001), page);
        Assert.Equal(description, Plan.Districts[0].About);
    }

    [Fact]
    public async Task A_district_can_be_divided_divided_another_way_and_cleared()
    {
        await _client.PostAsync("/studio/land", Form("divide"));
        Assert.Equal(new ParcelSize(32, 45, 1), Plan.Districts[0].Parcels);
        Assert.Contains("2 parcels, 250 m² on average, on 5% of the land.", WebUtility.HtmlDecode(await _client.GetStringAsync("/studio/land/cinnamon-gardens")));

        await _client.PostAsync("/studio/land/cinnamon-gardens", Form("again"));
        Assert.Equal(2, Plan.Districts[0].Parcels!.Seed);
        await _client.PostAsync("/studio/land/cinnamon-gardens", Form("save", name: "The Gardens", front: "5"));
        Assert.Equal(("The Gardens", new ParcelSize(32, 45, 2)), (Plan.Districts[0].Name, Plan.Districts[0].Parcels));
        await _client.PostAsync("/studio/land/cinnamon-gardens", Form("clear"));
        Assert.Null(Plan.Districts[0].Parcels);
    }

    [Theory]
    [InlineData("", Corners, "32", "Give it a name")]
    [InlineData("New", Corners, "32", "already a district with that name")]
    [InlineData("Plots", Corners, "32", "already a district with that name")]
    [InlineData("Fort", "", "32", "Draw a line round the district")]
    [InlineData("Fort", "7.9 79.84, 7.9 80.99", "32", "Draw a line round the district")]
    [InlineData("Fort", "5.9 79.84, 7.9 80.99, 7.8 80.99", "32", "has to be in Colombo")]
    [InlineData("Fort", "6.9323 79.8430, 6.9343 79.8450, 6.9343 79.8430, 6.9323 79.8450", "32", "crosses itself")]
    [InlineData("Fort", Corners, "1", "4 to 100 metres wide")]
    public async Task What_is_wrong_is_explained_and_nothing_is_kept(string name, string corners, string front, string message)
    {
        var response = await _client.PostAsync("/studio/land", Form("divide", name, corners, front));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        var page = await response.Content.ReadAsStringAsync();
        Assert.Contains(message, page);
        Assert.Contains("Green &amp; quiet</textarea>", page);
        Assert.False(File.Exists(InFolder("districts.json")));
    }

    [Fact]
    public async Task When_the_land_cannot_be_divided_the_plan_stays_as_it_was()
    {
        await _client.PostAsync("/studio/land", Form());
        var before = await File.ReadAllTextAsync(InFolder("districts.json"));
        using var broken = With(_app, "import sys; sys.exit('No room left')");
        var response = await broken.CreateClient().PostAsync("/studio/land/cinnamon-gardens", Form("divide"));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        Assert.Contains("The land could not be divided. No room left", await response.Content.ReadAsStringAsync());
        Assert.Equal(before, await File.ReadAllTextAsync(InFolder("districts.json")));
    }

    [Fact]
    public async Task A_plot_can_differ_from_its_district()
    {
        await _client.PostAsync("/studio/land", Form("divide"));
        var panel = WebUtility.HtmlDecode(await _client.GetStringAsync("/studio/land/plots/200e-0n"));
        Assert.Contains("Like the rest of Cinnamon Gardens, 32 × 45 m", panel);
        Assert.Contains("Town Hall has its own parcel here", panel);

        Task Choose(string parcels, string front = "12") => _client.PostAsync("/studio/land/plots/200e-0n",
            new FormUrlEncodedContent(new Dictionary<string, string> { ["parcels"] = parcels, ["front"] = front, ["depth"] = "30" }));
        await Choose("own");
        Assert.Equal(new ParcelSize(12, 30, 1), Plan.Plots["200e-0n"]);
        await Choose("open");
        Assert.Null(Plan.Plots["200e-0n"]);
        Assert.Matches("value=\"open\" checked", await _client.GetStringAsync("/studio/land/plots/200e-0n"));
        await Choose("district");
        Assert.Empty(Plan.Plots);
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync("/studio/land/plots/9e-9n")).StatusCode);
    }

    [Fact]
    public async Task A_district_can_start_from_a_boundary_on_the_map_and_be_deleted()
    {
        Assert.Contains("/studio/land/new?from=Cinnamon%20Gardens", await _client.GetStringAsync("/studio/land/new"));
        var form = await _client.GetStringAsync("/studio/land/new?from=Cinnamon%20Gardens");
        Assert.Contains("name=\"name\" value=\"Cinnamon Gardens\"", form);
        Assert.Contains("value=\"6.900000 79.860000, 6.910000 79.860000, 6.910000 79.870000\"", form);

        await _client.PostAsync("/studio/land", Form());
        Assert.DoesNotContain("from=Cinnamon", await _client.GetStringAsync("/studio/land/new"));
        await _client.PostAsync("/studio/land/cinnamon-gardens/delete", null);
        Assert.Empty(Plan.Districts);
    }

    [Fact]
    public async Task The_map_gets_new_plots_when_the_land_changes()
    {
        string Address(string page) => Regex.Match(page, "<land-plots src=\"([^\"]+)\"").Groups[1].Value;
        var before = Address(await _client.GetStringAsync("/studio/land"));
        await _client.PostAsync("/studio/land", Form("divide"));
        var after = Address(await _client.GetStringAsync("/studio/land"));
        Assert.NotEqual(before, after);

        var response = await _client.GetAsync(after);
        Assert.Contains("immutable", response.Headers.CacheControl!.ToString());
        var plots = JsonDocument.Parse(await response.Content.ReadAsStringAsync()).RootElement;
        Assert.Equal(2, plots.GetArrayLength());
        Assert.Equal(0, plots[0].GetProperty("district").GetInt32());
        Assert.Equal(1, plots[0].GetProperty("parcels").GetArrayLength());
        Assert.DoesNotContain("immutable", (await _client.GetAsync(before)).Headers.CacheControl!.ToString());
    }

    [Fact]
    public async Task Every_file_and_component_of_the_map_of_the_land_exists()
    {
        var html = await _client.GetStringAsync("/studio/land/new") + await _client.GetStringAsync("/studio/land/plots/0e-0n");
        foreach (var url in Regex.Matches(Regex.Replace(html, "\"/js/[^\"]+\":", ""), "/(?:map|css|js)/[^\", ]+").Select(m => m.Value).Distinct())
            Assert.True((await _client.GetAsync(url)).IsSuccessStatusCode, url);
        var main = await _client.GetStringAsync("/js/studio/main.js");
        var scripts = string.Concat(await Task.WhenAll(Regex.Matches(main, "\"\\./([a-z-]+\\.js)\"").Select(m => _client.GetStringAsync($"/js/studio/{m.Groups[1].Value}"))));
        foreach (var name in Regex.Matches(html, "<([a-z]+-[a-z]+)[ >]").Select(m => m.Groups[1].Value).Distinct())
            Assert.Contains($"customElements.define(\"{name}\"", scripts);
    }

    [Fact]
    public async Task It_works_before_the_land_has_been_measured()
    {
        File.Delete(InFolder("land.json"));
        Assert.Contains("generate-land.py", await _client.GetStringAsync("/studio/land"));
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync("/studio/land/plots")).StatusCode);
    }

    [Fact]
    public async Task The_studio_opens_on_the_land() =>
        Assert.Equal("/studio/land", (await _client.GetAsync("/studio")).RequestMessage!.RequestUri!.AbsolutePath);

    [Fact]
    public async Task Zoom_stops_at_100_metres_across_and_at_three_quarters_of_the_map() =>
        Assert.Contains(" closest=\"100\" farthest=\"0.75\"", await _client.GetStringAsync("/studio/land"));

    [Fact]
    public async Task Other_websites_and_computers_are_refused_and_production_has_none_of_it()
    {
        var foreign = new HttpRequestMessage(HttpMethod.Post, "/studio/land") { Content = Form() };
        foreign.Headers.Add("Sec-Fetch-Site", "cross-site");
        Assert.Equal(HttpStatusCode.Forbidden, (await _client.SendAsync(foreign)).StatusCode);
        var renamed = new HttpRequestMessage(HttpMethod.Get, "/studio/land");
        renamed.Headers.Host = "elsewhere.example";
        Assert.Equal(HttpStatusCode.Forbidden, (await _client.SendAsync(renamed)).StatusCode);
        Assert.False(File.Exists(InFolder("districts.json")));

        Assert.Contains("href=\"/studio\"", await _client.GetStringAsync("/"));
        using var production = _app.WithWebHostBuilder(host => host.UseEnvironment("Production"));
        var client = production.CreateClient();
        foreach (var url in new[] { "/studio", "/studio/land" }) Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(url)).StatusCode);
        Assert.DoesNotContain("href=\"/studio", await client.GetStringAsync("/"));
    }
}
