using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.Extensions.DependencyInjection;
using System.Net;
using System.Text.RegularExpressions;
using ColomboFolk.World;
using Microsoft.AspNetCore.Mvc.Testing;

namespace ColomboFolk.Tests;

public class MapPageTests(WebApplicationFactory<Program> factory) : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly HttpClient _client = factory.CreateClient();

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
    [InlineData("/places/lotus-tower")]
    [InlineData("/buildings/old-dutch-hospital")]
    public async Task Every_url_is_a_full_page_when_opened_directly(string url)
    {
        var response = await _client.GetAsync(url);
        var html = await response.Content.ReadAsStringAsync();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.StartsWith("<!doctype html>", html);
        Assert.Contains("id=\"stage\"", html);
        Assert.Contains("HX-Request-Type", response.Headers.Vary);
    }

    [Fact]
    public async Task Htmx_gets_only_the_panel()
    {
        var html = await GetPanel("/places/lotus-tower");

        Assert.Contains("<title>Lotus Tower</title>", html);
        Assert.Contains("<map-focus href=\"/places/lotus-tower\">", html);
        Assert.DoesNotContain("id=\"stage\"", html);
    }

    [Fact]
    public async Task Closing_the_panel_empties_it() =>
        Assert.DoesNotMatch("<(?!/?title)", await GetPanel("/"));

    [Fact]
    public async Task Opening_a_place_directly_marks_it_on_the_map()
    {
        var html = await _client.GetStringAsync("/places/town-hall");
        var current = Regex.Matches(html, "<a class=\"landmark\"[^>]*aria-current=\"page\"");

        Assert.Contains("href=\"/places/town-hall\"", Assert.Single(current).Value);
    }

    [Fact]
    public async Task Every_picture_on_the_map_exists()
    {
        var html = await _client.GetStringAsync("/");
        var pictures = Regex.Matches(html, "/sprites/[^\", ]+").Select(m => m.Value).Distinct().ToList();

        Assert.NotEmpty(pictures);
        foreach (var url in pictures)
            Assert.Equal("image/webp", (await _client.GetAsync(url)).Content.Headers.ContentType?.MediaType);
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
        // The map, the list, 14 places and however many buildings the studio has made.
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
    public async Task Unknown_addresses_are_404(string url) =>
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync(url)).StatusCode);

    [Fact]
    public async Task The_first_view_is_500_metres_wide()
    {
        var html = await _client.GetStringAsync("/");
        var start = Regex.Match(html, " start=\"[^ ]+ [^ ]+ ([^\"]+)\"").Groups[1].Value;
        // 500 m south-east on the ground, in map units
        var (x, _) = new Ground(500 / Math.Sqrt(2), -500 / Math.Sqrt(2)).ToWorld();
        Assert.Equal(x, double.Parse(start, System.Globalization.CultureInfo.InvariantCulture), 0.1);
    }

    [Fact]
    public async Task Zoom_stops_at_100_metres_across_and_at_three_quarters_of_the_map()
    {
        var html = await _client.GetStringAsync("/");
        Assert.Contains(" closest=\"122.5\" farthest=\"0.75\"", html);   // 100 m in map units
    }

    [Fact]
    public async Task Every_file_on_the_page_exists_and_is_cached_for_good()
    {
        var html = await _client.GetStringAsync("/");
        html = Regex.Replace(html, "\"/js/[^\"]+\":", "");   // names in the import map, not addresses
        var files = Regex.Matches(html, "/(?:map|sprites|css|js)/[^\", ]+").Select(m => m.Value).Distinct().ToList();

        Assert.True(files.Count > 150);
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
        var html = await _client.GetStringAsync("/places/lotus-tower");
        var used = Regex.Matches(html, "<([a-z]+-[a-z]+)[ >]").Select(m => m.Groups[1].Value).Distinct().ToList();
        Assert.Equal(5, used.Count);
        foreach (var name in used)
        {
            var url = Regex.Match(html, $"\"/js/components/{name}.js\":\"([^\"]+)\"").Groups[1].Value;
            Assert.Contains("?v=", url);
            Assert.Contains($"customElements.define(\"{name}\"", await _client.GetStringAsync(url));
        }
    }

    [Theory]
    [InlineData("/map/starboard/0/0-0.svg")]
    [InlineData("/map/starboard/0/0-0.svg?v=outdated00")]
    public async Task A_file_asked_for_without_its_current_version_is_not_kept(string url)
    {
        var response = await _client.GetAsync(url);
        Assert.Equal("image/svg+xml", response.Content.Headers.ContentType?.MediaType);
        Assert.DoesNotContain("immutable", response.Headers.CacheControl?.ToString() ?? "");
    }
}
