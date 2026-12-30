using ColomboFolk.Buildings;
using ColomboFolk.Rendering;
using ColomboFolk.World;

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
builder.Services.AddSingleton<Assets>();
builder.Services.AddSingleton<ViewRenderer>();
builder.Services.AddSingleton(services =>
{
    var env = services.GetRequiredService<IWebHostEnvironment>();
    return WorldMap.Load(Path.Combine(env.ContentRootPath, "Data", "world.json"));
});
builder.Services.AddSingleton(services =>
    BuildingCatalog.Load(Path.Combine(services.GetRequiredService<IWebHostEnvironment>().ContentRootPath, "Data")));
builder.Services.AddResponseCompression();

var app = builder.Build();

if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler("/error");
}

app.UseResponseCompression();
app.UsePermanentAssetCaching();
app.MapStaticAssets();

app.MapWorld();

app.Map("/error", () => Page.View("errors/500", title: "Something went wrong", statusCode: 500));
app.MapFallback(() => Page.View("errors/404", title: "Not found", statusCode: 404));

app.Run();
