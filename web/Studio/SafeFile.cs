namespace ColomboFolk.Studio;

public static class SafeFile
{
    /// <summary>Writes a whole file, or leaves the old one as it was: never half of it.</summary>
    public static void Write(string path, string text)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        File.WriteAllText(path + ".new", text);
        File.Move(path + ".new", path, overwrite: true);
    }
}
