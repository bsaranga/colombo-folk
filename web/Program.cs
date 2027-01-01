using ColomboFolk.Buildings;
using ColomboFolk.City;
using ColomboFolk.Rendering;
using ColomboFolk.Studio;
using ColomboFolk.World;
using Microsoft.AspNetCore.ResponseCompression;
using Microsoft.Extensions.Options;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<ColourOptions>()
    .BindConfiguration("Map", binder => binder.ErrorOnUnknownConfiguration = true)
    .Validate(options => options.Check())
    .ValidateOnStart();
builder.Services.AddOptions<StartView>()
    .BindConfiguration("Start", binder => binder.ErrorOnUnknownConfiguration = true)
    .Validate(start => start is { Lat: > 6 and < 8, Lon: > 79 and < 81, Width: >= 100 and <= 5000 },
        "appsettings.json, Start: needs Lat and Lon in Colombo, and Width from 100 to 5000 metres")
    .ValidateOnStart();
builder.Services.AddOptions<ZoomLimits>()
    .BindConfiguration("Zoom", binder => binder.ErrorOnUnknownConfiguration = true)
    .Validate<IOptions<StartView>>((zoom, start) => zoom.Closest >= 20 && zoom.Closest <= start.Value.Width && zoom.Farthest is >= 0.1 and <= 1,
        "appsettings.json, Zoom: needs Closest from 20 metres to the Width of Start, and Farthest from 0.1 to 1")
    .ValidateOnStart();
builder.Services.AddSingleton<Assets>();
builder.Services.AddSingleton<ViewRenderer>();
builder.Services.AddSingleton(services =>
{
    var env = services.GetRequiredService<IWebHostEnvironment>();
    return WorldMap.Load(Path.Combine(env.ContentRootPath, "Data", "world.json"));
});
builder.Services.AddSingleton<CatalogSource>();
builder.Services.AddTransient(services => services.GetRequiredService<CatalogSource>().Current);
var city = Path.Combine(builder.Environment.ContentRootPath, "Data", "city.json");
if (File.Exists(city)) builder.Services.AddSingleton(CityMap.Load(city));   // made by scripts/generate-city.py, not in git
if (builder.Environment.IsDevelopment()) builder.Services.AddStudio();
builder.Services.AddResponseCompression(options =>       // the last one is what .glb models are sent as
    options.MimeTypes = [.. ResponseCompressionDefaults.MimeTypes, "application/octet-stream"]);

var app = builder.Build();
_ = app.Services.GetRequiredService<CatalogSource>().Current;   // a broken file stops the app here

if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler("/error");
}

app.UseResponseCompression();
app.UsePermanentAssetCaching();
app.MapStaticAssets();

app.MapWorld();
if (app.Environment.IsDevelopment())
{
    app.MapSides();
    app.MapStudio();
}

app.Map("/error", () => Page.View("errors/500", title: "Something went wrong", statusCode: 500));
app.MapFallback(() => Page.View("errors/404", title: "Not found", statusCode: 404));

app.Run();
