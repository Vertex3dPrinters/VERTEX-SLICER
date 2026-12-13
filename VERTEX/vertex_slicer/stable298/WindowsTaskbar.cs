using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

internal static class WindowsTaskbar
{
    internal const string AppId = "Vertex3DPrinters.VertexSlicer";

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern int SetCurrentProcessExplicitAppUserModelID(string appId);

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern void SHChangeNotify(int eventId, uint flags, string item, IntPtr other);

    [DllImport("ole32.dll")]
    private static extern int PropVariantClear(ref PropVariant value);

    [StructLayout(LayoutKind.Sequential)]
    private struct PropertyKey
    {
        public Guid Format;
        public uint Id;
    }

    [StructLayout(LayoutKind.Explicit, Size = 24)]
    private struct PropVariant
    {
        [FieldOffset(0)] public ushort Type;
        [FieldOffset(8)] public IntPtr StringPointer;
    }

    [ComImport, Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IPropertyStore
    {
        void GetCount(out uint count);
        void GetAt(uint index, out PropertyKey key);
        void GetValue(ref PropertyKey key, out PropVariant value);
        void SetValue(ref PropertyKey key, ref PropVariant value);
        void Commit();
    }

    internal static void IdentifyProcess()
    {
        SetCurrentProcessExplicitAppUserModelID(AppId);
    }

    internal static void IdentifyShortcut(string path)
    {
        var shortcut = Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("00021401-0000-0000-C000-000000000046")));
        try
        {
            var file = (IPersistFile)shortcut;
            file.Load(path, 2);
            var store = (IPropertyStore)shortcut;
            var key = new PropertyKey { Format = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), Id = 5 };
            var appId = new PropVariant { Type = 31, StringPointer = Marshal.StringToCoTaskMemUni(AppId) };
            try
            {
                store.SetValue(ref key, ref appId);
                store.Commit();
                file.Save(path, true);
            }
            finally
            {
                PropVariantClear(ref appId);
            }
        }
        finally
        {
            Marshal.FinalReleaseComObject(shortcut);
        }
        const int updateItem = 0x00002000;
        const uint pathUnicode = 0x0005;
        SHChangeNotify(updateItem, pathUnicode, path, IntPtr.Zero);
    }
}
