using System.Net;
using System.Text.RegularExpressions;
using ColomboFolk.World;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace ColomboFolk.Tests;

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
        Assert.Contains("side=\"starboard\"", await client.GetStringAsync("/"));

        var response = await Choose(client, "larboard", "http://localhost/places/town-hall");   // follows the redirect

        Assert.Equal("/places/town-hall", response.RequestMessage!.RequestUri!.AbsolutePath);
        Assert.Contains("side=\"larboard\"", await response.Content.ReadAsStringAsync());
        Assert.Contains("side=\"larboard\"", await client.GetStringAsync("/"));
        Assert.Contains("Cookie", (await client.GetAsync("/")).Headers.Vary);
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
    [InlineData("http://elsewhere.example/places", "/")]
    [InlineData("http://localhost//elsewhere.example", "/")]
    [InlineData(null, "/")]
    public async Task It_never_leads_to_another_site(string? from, string expected)
    {
        var response = await Choose(factory.CreateClient(new() { AllowAutoRedirect = false }), "larboard", from);
        Assert.Equal(HttpStatusCode.SeeOther, response.StatusCode);
        Assert.Equal(expected, response.Headers.Location!.OriginalString);
    }

    [Fact]
    public async Task Unknown_sides_are_refused() =>
        Assert.Equal(HttpStatusCode.BadRequest, (await Choose(factory.CreateClient(), "upside-down")).StatusCode);
}
