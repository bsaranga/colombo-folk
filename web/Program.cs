using ColomboFolk.Buildings;
using ColomboFolk.Rendering;
using ColomboFolk.World;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<ColourOptions>()
    .BindConfiguration("Map", binder => binder.ErrorOnUnknownConfiguration = true)
    .Validate(options => options.Check())
    .ValidateOnStart();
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
app.MapStaticAssets();

app.MapWorld();

app.Map("/error", () => Page.View("errors/500", title: "Something went wrong", statusCode: 500));
app.MapFallback(() => Page.View("errors/404", title: "Not found", statusCode: 404));

app.Run();
