using System.Net;
using System.Text.RegularExpressions;
using Microsoft.AspNetCore.Mvc.Testing;

namespace ColomboCommons.Tests;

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
        Assert.Contains("data-place=\"/places/lotus-tower\"", html);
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
        var pictures = Regex.Matches(html, "/sprites/[^\"]+").Select(m => m.Value).Distinct().ToList();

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
        Assert.Equal(17, seen.Count);   // map, list, 14 places and 1 building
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
    public async Task Geography_is_served_as_svg()
    {
        var response = await _client.GetAsync("/map/geography.svg");
        Assert.Equal("image/svg+xml", response.Content.Headers.ContentType?.MediaType);
        Assert.NotNull(response.Headers.ETag);
    }
}
