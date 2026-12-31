using System.Runtime.InteropServices;
using Windows.Graphics.Capture;
using Windows.Graphics.DirectX;
using Windows.Graphics.DirectX.Direct3D11;
using Windows.Graphics.Imaging;
using WinRT;

namespace Ludoglot;

/// <summary>One picture of the chosen window alone, so the overlay is never read.</summary>
internal static class Capture
{
    private static readonly TimeSpan Wait = TimeSpan.FromSeconds(3);
    private static readonly Guid Dxgi = new("54ec77fa-1377-44e6-8c32-88fd5f44c84c");
    private static readonly Guid Item = new("79C3F95B-31F7-4EC2-A464-632EF5D30760");

    [ComImport, Guid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IItemFactory
    {
        nint CreateForWindow(nint window, in Guid type);
        nint CreateForMonitor(nint monitor, in Guid type);
    }

    internal static async Task<SoftwareBitmap> Window(nint window)
    {
        using var device = Device();
        var item = ItemOf(window);
        using var pool = Direct3D11CaptureFramePool.CreateFreeThreaded(
            device, DirectXPixelFormat.B8G8R8A8UIntNormalized, 1, item.Size);
        using var session = pool.CreateCaptureSession(item);
        session.IsCursorCaptureEnabled = false;
        if (OperatingSystem.IsWindowsVersionAtLeast(10, 0, 22000)) session.IsBorderRequired = false;
        var arrived = new TaskCompletionSource<Direct3D11CaptureFrame>(
            TaskCreationOptions.RunContinuationsAsynchronously);
        pool.FrameArrived += (sender, _) =>
        {
            if (sender.TryGetNextFrame() is { } frame && !arrived.TrySetResult(frame)) frame.Dispose();
        };
        session.StartCapture();
        // Complete the source itself so a late frame is disposed by the callback.
        using var timeout = new CancellationTokenSource(Wait);
        using var registration = timeout.Token.Register(() => arrived.TrySetException(new TimeoutException()));
        using var picture = await arrived.Task;
        return await SoftwareBitmap.CreateCopyFromSurfaceAsync(picture.Surface, BitmapAlphaMode.Premultiplied);
    }

    private static GraphicsCaptureItem ItemOf(nint window)
    {
        var made = GraphicsCaptureItem.As<IItemFactory>().CreateForWindow(window, Item);
        try { return GraphicsCaptureItem.FromAbi(made); }
        finally { Marshal.Release(made); }
    }

    private static IDirect3DDevice Device()
    {
        const int hardware = 1, software = 5;
        const uint blueFirst = 0x20, sdk = 7;
        nint device = 0, context = 0, dxgi = 0, made = 0;
        try
        {
            if (Native.D3D11CreateDevice(0, hardware, 0, blueFirst, 0, 0, sdk, out device, out _, out context) < 0)
                Marshal.ThrowExceptionForHR(Native.D3D11CreateDevice(
                    0, software, 0, blueFirst, 0, 0, sdk, out device, out _, out context));
            Marshal.ThrowExceptionForHR(Marshal.QueryInterface(device, in Dxgi, out dxgi));
            Marshal.ThrowExceptionForHR(Native.CreateDirect3D11DeviceFromDXGIDevice(dxgi, out made));
            return MarshalInterface<IDirect3DDevice>.FromAbi(made);
        }
        finally
        {
            foreach (var pointer in new[] { made, dxgi, context, device })
                if (pointer != 0) Marshal.Release(pointer);
        }
    }
}
