using System.Net;
using System.Text.RegularExpressions;
using ColomboFolk.World;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace ColomboFolk.Tests;

/// <summary>The flat map that the studio draws on, and its two sides.</summary>
public class SideTests(WebApplicationFactory<Program> factory) : IClassFixture<WebApplicationFactory<Program>>
{
    private async Task<HttpResponseMessage> Choose(HttpClient client, string side, string? from = null)
    {
        var request = new HttpRequestMessage(HttpMethod.Post, "/settings/side") { Content = new FormUrlEncodedContent([new("side", side)]) };
        if (from is not null) request.Headers.Referrer = new(from);
        return await client.SendAsync(request);
    }

    [Fact]
    public async Task The_choice_is_remembered_and_leads_back_to_the_same_page()
    {
        var client = factory.CreateClient();
        Assert.Contains("side=\"starboard\"", await client.GetStringAsync("/studio"));

        var response = await Choose(client, "larboard", "http://localhost/studio/new");   // follows the redirect

        Assert.Equal("/studio/new", response.RequestMessage!.RequestUri!.AbsolutePath);
        Assert.Contains("side=\"larboard\"", await response.Content.ReadAsStringAsync());
        Assert.Contains("side=\"larboard\"", await client.GetStringAsync("/studio"));
        Assert.Contains("Cookie", (await client.GetAsync("/studio")).Headers.Vary);
    }

    [Fact]
    public async Task Each_side_loads_only_its_own_files()
    {
        foreach (var (side, other) in new[] { ("starboard", "larboard"), ("larboard", "starboard") })
        {
            var html = await (await Choose(factory.CreateClient(), side)).Content.ReadAsStringAsync();
            Assert.Contains($"/map/{side}/", html);
            Assert.DoesNotContain($"/map/{other}/", html);
            Assert.DoesNotContain($"/sprites/{other}/", html);
        }
    }

    [Fact]
    public async Task Every_place_can_be_seen_and_opened_from_every_side()
    {
        var world = factory.Services.GetRequiredService<WorldMap>();
        foreach (var side in new[] { "starboard", "larboard" })
        {
            var html = await (await Choose(factory.CreateClient(), side)).Content.ReadAsStringAsync();
            foreach (var place in world.Places)
            {
                var link = Assert.Single(Regex.Matches(html, $"<a class=\"landmark\" href=\"/places/{place.Slug}\".*?</a>")).Value;
                Assert.Matches("<image |class=\"block\"", link);
            }
            Assert.Matches("<a class=\"building\".*?(<image |class=\"block\").*?</a>", html);
        }
    }

    [Theory]
    [InlineData("http://elsewhere.example/places", "/studio")]
    [InlineData("http://localhost//elsewhere.example", "/studio")]
    [InlineData(null, "/studio")]
    public async Task It_never_leads_to_another_site(string? from, string expected)
    {
        var response = await Choose(factory.CreateClient(new() { AllowAutoRedirect = false }), "larboard", from);
        Assert.Equal(HttpStatusCode.SeeOther, response.StatusCode);
        Assert.Equal(expected, response.Headers.Location!.OriginalString);
    }

    [Fact]
    public async Task Unknown_sides_are_refused() =>
        Assert.Equal(HttpStatusCode.BadRequest, (await Choose(factory.CreateClient(), "upside-down")).StatusCode);

    [Fact]
    public async Task Every_picture_on_the_map_exists()
    {
        var html = await factory.CreateClient().GetStringAsync("/studio");
        var pictures = Regex.Matches(html, "/sprites/[^\", ]+").Select(m => m.Value).Distinct().ToList();

        Assert.NotEmpty(pictures);
        foreach (var url in pictures)
            Assert.Equal("image/webp", (await factory.CreateClient().GetAsync(url)).Content.Headers.ContentType?.MediaType);
    }

    [Fact]
    public async Task Zoom_stops_at_100_metres_across_and_at_three_quarters_of_the_map()
    {
        var html = await factory.CreateClient().GetStringAsync("/studio");
        Assert.Contains(" closest=\"122.5\" farthest=\"0.75\"", html);   // 100 m in map units
    }

    [Fact]
    public async Task Every_file_and_component_of_the_flat_map_exists()
    {
        var client = factory.CreateClient();
        var html = await client.GetStringAsync("/studio/new");
        var files = Regex.Matches(Regex.Replace(html, "\"/js/[^\"]+\":", ""), "/(?:map|sprites|css|js)/[^\", ]+").Select(m => m.Value).Distinct().ToList();
        Assert.True(files.Count > 150);
        foreach (var url in files) Assert.True((await client.GetAsync(url)).IsSuccessStatusCode, url);

        var used = Regex.Matches(html, "<([a-z]+-[a-z]+)[ >]").Select(m => m.Groups[1].Value).Distinct().ToList();
        Assert.Equal(5, used.Count);
        var main = await client.GetStringAsync("/js/studio/main.js");
        foreach (var name in used)
        {
            Assert.Contains($"\"./{name}.js\"", main);
            Assert.Contains($"customElements.define(\"{name}\"", await client.GetStringAsync($"/js/studio/{name}.js"));
        }
    }
}
