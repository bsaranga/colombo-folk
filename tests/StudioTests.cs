using System.Net;
using System.Text.RegularExpressions;
using ColomboFolk.Studio;
using ColomboFolk.World;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace ColomboFolk.Tests;

/// <summary>Works in a folder of its own, with a stand-in for the painting script.</summary>
public sealed class StudioTests : IClassFixture<WebApplicationFactory<Program>>, IDisposable
{
    private const string Corners = "6.9323 79.8430, 6.9325 79.8432, 6.9323 79.8434, 6.9321 79.8432";
    private readonly DirectoryInfo _folder = Directory.CreateTempSubdirectory("slots");
    private readonly WebApplicationFactory<Program> _app;
    private readonly HttpClient _client;

    public StudioTests(WebApplicationFactory<Program> factory)
    {
        _app = factory.WithWebHostBuilder(host => host.UseSetting("Studio:Slots", _folder.FullName).UseSetting("Studio:Script", Script("print('step: Painting', flush=True)")));
        _client = _app.CreateClient();
    }

    public void Dispose()
    {
        _app.Dispose();
        _folder.Delete(recursive: true);
    }

    private string Script(string code)
    {
        var path = Path.Combine(_folder.FullName, $"{Guid.NewGuid():N}.py");
        File.WriteAllText(path, code);
        return path;
    }

    private static FormUrlEncodedContent Form(string then = "save", string name = "St Paul's Church", string corners = Corners, string height = "14",
        string prompt = "A white church with a red roof.\n\nIt has a tower.") => new(new Dictionary<string, string>
        { ["name"] = name, ["kind"] = "building", ["about"] = "A church: in Fort", ["height"] = height, ["corners"] = corners, ["prompt"] = prompt, ["then"] = then });

    [Fact]
    public async Task A_slot_is_kept_as_markdown_and_can_be_edited()
    {
        var response = await _client.PostAsync("/studio", Form());
        Assert.Equal("/studio/st-pauls-church", response.RequestMessage!.RequestUri!.AbsolutePath);

        var file = await File.ReadAllTextAsync(Path.Combine(_folder.FullName, "st-pauls-church.md"));
        Assert.StartsWith("---\nname: St Paul's Church\nkind: building\nabout: A church: in Fort\nheight: 14\ncorners: 6.9323000 79.8430000, ", file);
        Assert.EndsWith("---\n\nA white church with a red roof.\n\nIt has a tower.\n", file);

        var page = await _client.GetStringAsync("/studio/st-pauls-church");
        Assert.Contains("It has a tower.</textarea>", page);
        Assert.Contains("name=\"corners\" value=\"6.9323000 79.8430000, ", page);

        await _client.PostAsync("/studio/st-pauls-church", Form(name: "St Peter's Church"));
        Assert.Equal("St Peter's Church", _app.Services.GetRequiredService<SlotStore>().Find("st-pauls-church")!.Name);
        Assert.Matches("<a class=\"slot\" href=\"/studio/st-pauls-church\"", await _client.GetStringAsync("/studio"));
        Assert.DoesNotContain("class=\"slot\"", await _client.GetStringAsync("/"));
    }

    [Theory]
    [InlineData("", Corners, "14", "Give it a name")]
    [InlineData("Town Hall", Corners, "14", "already something with that name")]
    [InlineData("New", Corners, "14", "already something with that name")]
    [InlineData("Church", "", "14", "Draw the slot")]
    [InlineData("Church", "nonsense", "14", "Draw the slot")]
    [InlineData("Church", "7.5 79.8430, 7.5001 79.8432, 7.5003 79.8434", "14", "on the map")]
    [InlineData("Church", "6.9323 79.8430, 6.9325 79.8432, 6.9325 79.8430, 6.9323 79.8432", "14", "crosses itself")]
    [InlineData("Church", "6.93 79.84, 6.95 79.84, 6.95 79.86", "14", "at most 500 metres")]
    [InlineData("Church", Corners, "0", "height must be")]
    public async Task What_is_wrong_is_explained_and_what_was_typed_is_kept(string name, string corners, string height, string message)
    {
        var response = await _client.PostAsync("/studio", Form(name: name, corners: corners, height: height));
        var page = await response.Content.ReadAsStringAsync();
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        Assert.Contains(message, page);
        Assert.Contains("It has a tower.</textarea>", page);
        Assert.Empty(_folder.GetFiles("*.md"));
    }

    [Fact]
    public async Task Generate_saves_paints_and_then_fetches_the_map_again()
    {
        await _client.PostAsync("/studio", Form("generate"));
        var progress = await Finished(_client, "st-pauls-church");
        Assert.Contains("both sides are on the map", progress);
        Assert.Contains("hx-target=\"city-map\"", progress);
        Assert.DoesNotContain("hx-target=\"city-map\"", Regex.Match(await _client.GetStringAsync("/studio/st-pauls-church"), "<p id=\"progress\".*?</p>").Value);
    }

    [Fact]
    public async Task The_agent_needs_no_prompt_and_shows_its_photos_and_cost()
    {
        const string code = """
            import json, pathlib, sys
            work = pathlib.Path(__file__).parent / "work" / sys.argv[1]
            work.mkdir(parents=True)
            photo = lambda title, page: {"file": "1.jpg", "title": title, "page": page, "licence": "CC BY 4.0", "credit": "A. Person"}
            (work / "references.json").write_text(json.dumps([photo("The <church>", "https://example.org/church"), photo("Odd", "javascript:alert(1)")]))
            print("step: Reading about the place", flush=True)
            print("done: 2 photos used, cost $0.12.", flush=True)
            """;
        using var app = _app.WithWebHostBuilder(host => host.UseSetting("Studio:Agent", Script(code)));
        var client = app.CreateClient();
        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await client.PostAsync("/studio", Form("generate", prompt: ""))).StatusCode);

        await client.PostAsync("/studio", Form("agent", prompt: ""));
        Assert.Contains("both sides are on the map. 2 photos used, cost $0.12.", await Finished(client, "st-pauls-church"));
        var page = await client.GetStringAsync("/studio/st-pauls-church");
        Assert.Contains("href=\"https://example.org/church\" target=\"_blank\" rel=\"noreferrer\">The &lt;church&gt;</a>", page);
        Assert.DoesNotContain("javascript:", page);
    }

    [Fact]
    public async Task A_failed_painting_says_why()
    {
        using var app = _app.WithWebHostBuilder(host => host.UseSetting("Studio:Script", Script("import sys; sys.exit('The image model is missing')")));
        var client = app.CreateClient();
        await client.PostAsync("/studio", Form("generate"));
        Assert.Contains("The image model is missing", await Finished(client, "st-pauls-church"));
    }

    [Fact]
    public async Task Deleting_a_slot_removes_its_file()
    {
        await _client.PostAsync("/studio", Form());
        await _client.PostAsync("/studio/st-pauls-church/delete", null);
        Assert.Empty(_folder.GetFiles("*.md"));
        Assert.Equal(HttpStatusCode.NotFound, (await _client.GetAsync("/studio/st-pauls-church")).StatusCode);
    }

    [Fact]
    public async Task Other_websites_and_computers_are_refused()
    {
        var foreign = new HttpRequestMessage(HttpMethod.Post, "/studio") { Content = Form() };
        foreign.Headers.Add("Sec-Fetch-Site", "cross-site");
        Assert.Equal(HttpStatusCode.Forbidden, (await _client.SendAsync(foreign)).StatusCode);

        var renamed = new HttpRequestMessage(HttpMethod.Get, "/studio");
        renamed.Headers.Host = "elsewhere.example";
        Assert.Equal(HttpStatusCode.Forbidden, (await _client.SendAsync(renamed)).StatusCode);
        Assert.Empty(_folder.GetFiles("*.md"));
    }

    [Fact]
    public async Task There_is_no_studio_outside_development()
    {
        using var app = _app.WithWebHostBuilder(host => host.UseEnvironment("Production"));
        var client = app.CreateClient();
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync("/studio")).StatusCode);
        Assert.DoesNotContain("href=\"/studio", await client.GetStringAsync("/"));
        Assert.Equal(HttpStatusCode.NotFound, (await client.PostAsync("/settings/side", null)).StatusCode);
    }

    private static async Task<string> Finished(HttpClient client, string slug)
    {
        for (var i = 0; i < 100; i++)
        {
            var progress = await client.GetStringAsync($"/studio/{slug}/progress");
            if (!progress.Contains("delay:2s")) return progress;
            await Task.Delay(50);
        }
        throw new TimeoutException();
    }
}
