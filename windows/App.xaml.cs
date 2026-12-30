using System.IO;
using System.Windows;

namespace Ludoglot;

public partial class App : Application
{
    private Mutex? only;

    protected override void OnStartup(StartupEventArgs e)
    {
        // Two copies would write the same profiles and load the model twice.
        only = new Mutex(true, @"Local\Ludoglot", out var first);
        if (!first)
        {
            MessageBox.Show("Ludoglot is already open.", "Ludoglot");
            Shutdown();
            return;
        }
        Journal.Open(Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Ludoglot"));
        DispatcherUnhandledException += (_, problem) => Journal.Add(problem.Exception);
        base.OnStartup(e);
    }
}
