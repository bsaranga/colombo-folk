using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.Extensions.DependencyInjection;
using System.Net;
using System.Text.RegularExpressions;
using ColomboFolk.City;
using ColomboFolk.World;
using Microsoft.AspNetCore.Mvc.Testing;

namespace ColomboFolk.Tests;

/// <summary>The pages of the game. The city itself is not in git: until it is made, its place is taken by a message.</summary>
public class CityPageTests(WebApplicationFactory<Program> factory) : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly HttpClient _client = factory.CreateClient();
    private readonly bool _made = factory.Services.GetService<CityMap>() is not null;

    private async Task<string> GetPanel(string url)
    {
        var request = new HttpRequestMessage(HttpMethod.Get, url);
        request.Headers.Add("HX-Request-Type", "partial");
        var response = await _client.SendAsync(request);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadAsStringAsync();
    }

    [Theory]
    [InlineData("/")]
    [InlineData("/places")]
    [InlineData("/places/beira-clock-tower")]
    [InlineData("/buildings/old-dutch-hospital")]
    public async Task Every_url_is_a_full_page_when_opened_directly(string url)
    {
        var response = await _client.GetAsync(url);
        var html = await response.Content.ReadAsStringAsync();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.StartsWith("<!doctype html>", html);
        Assert.Contains("<city-scene ", html);
        Assert.Contains("HX-Request-Type", response.Headers.Vary);
    }

    [Fact]
    public async Task Htmx_gets_only_the_panel()
    {
        var html = await GetPanel("/places/beira-clock-tower");

        Assert.Contains("<title>Beira Clock Tower</title>", html);
        Assert.Contains("<map-focus href=\"/places/beira-clock-tower\">", html);
        Assert.DoesNotContain("<city-scene ", html);
    }

    [Fact]
    public async Task Closing_the_panel_empties_it() =>
        Assert.DoesNotMatch("<(?!/?title)", await GetPanel("/"));

    [Fact]
    public async Task Opening_a_place_directly_marks_its_sign()
    {
        var html = await _client.GetStringAsync("/places/town-hall");
        var current = Regex.Matches(html, "<a class=\"sign\"[^>]*aria-current=\"page\"");

        Assert.Contains("href=\"/places/town-hall\"", Assert.Single(current).Value);
    }

    [Fact]
    public async Task Every_link_on_the_site_leads_somewhere()
    {
        var seen = new HashSet<string>();
        var queue = new Queue<string>(["/"]);
        while (queue.TryDequeue(out var url))
        {
            if (!seen.Add(url)) continue;
            var html = await _client.GetStringAsync(url);   // throws on 404
            foreach (Match link in Regex.Matches(html, "href=\"(/(?:(?:places|buildings)[^\"]*)?)\"")) queue.Enqueue(link.Groups[1].Value);
        }
        // The city, the list, 14 places and however many buildings there are.
        var data = Path.Combine(factory.Services.GetRequiredService<IWebHostEnvironment>().ContentRootPath, "Data", "buildings.json");
        using var buildings = JsonDocument.Parse(await File.ReadAllTextAsync(data));
        Assert.Equal(16 + buildings.RootElement.GetArrayLength(), seen.Count);
    }

    [Fact]
    public async Task Names_are_escaped()
    {
        var html = await GetPanel("/places/st-anthonys-shrine");
        Assert.Contains("St Anthony&#x27;s Shrine", html);
    }

    [Theory]
    [InlineData("/places/atlantis")]
    [InlineData("/buildings/atlantis")]
    [InlineData("/nope")]
    [InlineData("/city")]
    public async Task Unknown_addresses_are_404(string url) =>
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync(url)).StatusCode);

    [Fact]
    public async Task Every_file_on_the_page_exists_and_is_cached_for_good()
    {
        var html = await _client.GetStringAsync("/");
        html = Regex.Replace(html, "\"/js/[^\"]+\":", "");   // names in the import map, not addresses
        var files = Regex.Matches(html, "/(?:city|css|js|map|instruments)/[^\", ]+").Select(m => m.Value).Distinct().ToList();

        Assert.True(files.Count > (_made ? 60 : 8));
        foreach (var url in files)
        {
            var response = await _client.GetAsync(url);
            Assert.True(response.IsSuccessStatusCode, url);
            Assert.Equal("public, max-age=31536000, immutable", response.Headers.CacheControl?.ToString().Replace("max-age=31536000, public", "public, max-age=31536000"));
        }
    }

    [Fact]
    public async Task Every_component_on_the_page_is_defined_and_versioned()
    {
        var html = await _client.GetStringAsync("/places/beira-clock-tower");
        var used = Regex.Matches(html, "<([a-z]+-[a-z]+)[ >]").Select(m => m.Groups[1].Value).Distinct().ToList();
        Assert.Equal(_made ? ["city-scene", "map-focus", "city-chart", "city-compass"] : ["city-scene", "map-focus"], used);
        foreach (var name in used)
        {
            var url = Regex.Match(html, $"\"/js/components/{name}.js\":\"([^\"]+)\"").Groups[1].Value;
            Assert.Contains("?v=", url);
            Assert.Contains($"customElements.define(\"{name}\"", await _client.GetStringAsync(url));
        }
    }

    [Theory]
    [InlineData("/map/0/0-0.svg")]
    [InlineData("/map/0/0-0.svg?v=outdated00")]
    public async Task A_file_asked_for_without_its_current_version_is_not_kept(string url)
    {
        var response = await _client.GetAsync(url);
        Assert.Equal("image/svg+xml", response.Content.Headers.ContentType?.MediaType);
        Assert.DoesNotContain("immutable", response.Headers.CacheControl?.ToString() ?? "");
    }

    [Fact]
    public async Task The_first_view_is_500_metres_wide() =>
        Assert.Matches(" start=\"-?[\\d.]+ -?[\\d.]+ 500.0\"", await _client.GetStringAsync("/"));

    [Fact]
    public async Task Every_place_has_a_sign_where_it_stands()
    {
        var world = factory.Services.GetRequiredService<WorldMap>();
        var html = await _client.GetStringAsync("/");
        foreach (var place in world.Places)
            Assert.Single(Regex.Matches(html, $"<a class=\"sign\" href=\"/places/{place.Slug}\" hx-get=\"/places/{place.Slug}\" data-at=\"{place.East:F1} {place.North:F1} [\\d.]+ [\\d.]+\""));
    }

    [Fact]
    public async Task Without_a_city_the_page_says_how_to_make_one()
    {
        var html = await _client.GetStringAsync("/");
        Assert.Equal(_made, html.Contains("application/json"));
        Assert.Equal(!_made, html.Contains("scripts/generate-city.py"));
    }

    [Fact]
    public async Task The_sources_of_the_map_are_credited()
    {
        var footer = Regex.Match(await _client.GetStringAsync("/"), "<footer>.*</footer>", RegexOptions.Singleline).Value;
        Assert.Contains("OpenStreetMap</a> contributors", footer);
        Assert.Contains("Produced using Copernicus WorldDEM-30 ©", footer);   // the words its licence asks for
    }

    [Fact]
    public async Task Players_do_not_load_the_studio() =>
        Assert.DoesNotMatch("(modulepreload|stylesheet)\" href=\"/(js/studio|css/map)", await _client.GetStringAsync("/"));
}
