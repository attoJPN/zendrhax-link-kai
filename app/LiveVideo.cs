using System.Collections.Concurrent;
using System.Runtime.InteropServices;

namespace MuseWindows;

/// <summary>
/// El vídeo en directo de Muse durante una llamada (H.264, trozo a trozo según llega), abierto con el decodificador
/// de Windows (Media Foundation). Trabaja en su propio hilo: los trozos entran por <see cref="Push"/> y los cuadros
/// salen por <c>shown</c>, en ese hilo. No guarda nada: cada cuadro se dibuja y se tira.
/// </summary>
internal sealed class LiveVideo : IDisposable
{
    /// <summary>Un cuadro NV12 tal como lo da Windows.</summary>
    public readonly record struct Frame(byte[] Nv12, int Stride, int Rows, int Width, int Height);

    private const int MaxSide = 4096, MaxWaiting = 250;        // 10 segundos de trozos sin abrir: algo va mal
    private const int NeedMoreInput = unchecked((int)0xC00D6D72), StreamChange = unchecked((int)0xC00D6D61),
        NotAccepting = unchecked((int)0xC00D36B5);
    private const int ProvidesSamples = 0x100, CanProvideSamples = 0x200;
    private const int BeginStreaming = 0x10000000, StartOfStream = 0x10000003;
    private const long FrameTicks = 400_000;                    // 25 por segundo, en unidades de 100 ns

    private static readonly Guid H264Decoder = new("62ce7e72-4c71-4d20-b15d-452831a87d9d");
    private static readonly Guid MajorType = new("48eba18e-f8c9-4687-bf11-0a74c9f96a8f");
    private static readonly Guid SubType = new("f7e34c9a-42e8-4714-b74b-cb29d72c35e5");
    private static readonly Guid FrameSize = new("1652c33d-d6b2-4012-b834-72030849a37d");
    private static readonly Guid Stride = new("644b4e48-1e02-4516-b0eb-c01ca9d49ac6");
    private static readonly Guid Aperture = new("d7388766-18fe-48c6-a177-ee894867c8c4");
    private static readonly Guid Video = new("73646976-0000-0010-8000-00aa00389b71");
    private static readonly Guid H264 = new("34363248-0000-0010-8000-00aa00389b71");
    private static readonly Guid Nv12 = new("3231564e-0000-0010-8000-00aa00389b71");
    private static readonly Guid LowLatency = new("9c27891a-ed7a-40e1-88e8-b22727a024ee");

    private readonly BlockingCollection<byte[]> _units = new();
    private readonly Action<Frame> _shown;
    private readonly Thread _thread;
    private int _stride, _rows, _width, _height;
    private long _time;
    private volatile bool _failed;

    public LiveVideo(Action<Frame> shown)
    {
        _shown = shown;
        _thread = new Thread(Run) { IsBackground = true, Name = "muse-live-video" };
        _thread.SetApartmentState(ApartmentState.MTA);
        _thread.Start();
    }

    /// <summary>Ya no puede: un Windows sin el decodificador (las ediciones N) o un vídeo que no se entiende.</summary>
    public bool Failed => _failed;

    /// <summary>El siguiente trozo, en su orden. No espera.</summary>
    public void Push(byte[] unit)
    {
        if (_failed || _units.IsAddingCompleted || unit.Length == 0)
        {
            return;
        }
        if (_units.Count > MaxWaiting)
        {
            _failed = true;         // saltarse trozos rompería la imagen hasta el siguiente cuadro clave, que tarda
            Paths.LogAppNote("The live video of the Muse fell behind and was stopped");
            return;
        }
        try
        {
            _units.Add(unit);
        }
        catch (InvalidOperationException)
        {
        }
    }

    public void Dispose()
    {
        _units.CompleteAdding();
        _thread.Join(TimeSpan.FromSeconds(2));
    }

    private void Run()
    {
        ITransform? decoder = null;
        var started = false;
        try
        {
            Marshal.ThrowExceptionForHR(MFStartup(0x00020070, 1 /* sin red */));
            started = true;
            decoder = (ITransform)Activator.CreateInstance(Type.GetTypeFromCLSID(H264Decoder, true)!)!;
            if (decoder.GetAttributes(out var settings) == 0 && settings is not null)
            {
                settings.SetUINT32(LowLatency, 1);      // cada cuadro sale en cuanto entra, sin esperar a los siguientes
                Marshal.ReleaseComObject(settings);
            }
            Marshal.ThrowExceptionForHR(MFCreateMediaType(out var input));
            input.SetGUID(MajorType, Video);
            input.SetGUID(SubType, H264);
            Marshal.ThrowExceptionForHR(decoder.SetInputType(0, input, 0));
            Marshal.ReleaseComObject(input);
            Output(decoder);
            _ = decoder.ProcessMessage(BeginStreaming, IntPtr.Zero);
            _ = decoder.ProcessMessage(StartOfStream, IntPtr.Zero);
            foreach (var unit in _units.GetConsumingEnumerable())
            {
                if (!_failed)
                {
                    Feed(decoder, unit);
                }
            }
        }
        catch (Exception error)
        {
            _failed = true;
            Paths.LogAppNote($"The live video of the Muse could not be shown: {error.GetType().Name} {error.HResult:X8}");
        }
        finally
        {
            if (decoder is not null) Marshal.ReleaseComObject(decoder);
            if (started) _ = MFShutdown();
        }
    }

    /// <summary>Elige NV12 de entre lo que el decodificador ofrece y anota cómo vienen los cuadros.</summary>
    private void Output(ITransform decoder)
    {
        for (var index = 0; decoder.GetOutputAvailableType(0, index, out var type) == 0 && type is not null; index++)
        {
            try
            {
                if (type.GetGUID(SubType, out var format) != 0 || format != Nv12)
                {
                    continue;
                }
                Marshal.ThrowExceptionForHR(decoder.SetOutputType(0, type, 0));
                if (type.GetUINT64(FrameSize, out var size) == 0)
                {
                    (_width, _rows) = ((int)(size >> 32), (int)(size & 0xFFFFFFFF));
                    _height = _rows;
                    _stride = type.GetUINT32(Stride, out var told) == 0 && told > 0 ? told : _width;
                    var area = new byte[16];        // lo que se ve, si el cuadro trae relleno
                    if (type.GetBlob(Aperture, area, area.Length, out var got) == 0 && got == area.Length)
                    {
                        int wide = BitConverter.ToInt32(area, 8), high = BitConverter.ToInt32(area, 12);
                        if (wide > 0 && wide <= _width && high > 0 && high <= _rows && BitConverter.ToInt32(area, 0) == 0
                            && BitConverter.ToInt32(area, 4) == 0)
                        {
                            (_width, _height) = (wide, high);
                        }
                    }
                }
                return;
            }
            finally
            {
                Marshal.ReleaseComObject(type);
            }
        }
        throw new NotSupportedException("The decoder offers no NV12");
    }

    private void Feed(ITransform decoder, byte[] unit)
    {
        Marshal.ThrowExceptionForHR(MFCreateMemoryBuffer(unit.Length, out var buffer));
        Marshal.ThrowExceptionForHR(MFCreateSample(out var sample));
        try
        {
            buffer.Lock(out var bytes, out _, out _);
            Marshal.Copy(unit, 0, bytes, unit.Length);
            buffer.Unlock();
            buffer.SetCurrentLength(unit.Length);
            sample.AddBuffer(buffer);
            sample.SetSampleTime(_time);
            sample.SetSampleDuration(FrameTicks);
            _time += FrameTicks;
            var result = decoder.ProcessInput(0, sample, 0);
            if (result == NotAccepting)
            {
                Drain(decoder);
                result = decoder.ProcessInput(0, sample, 0);
            }
            Marshal.ThrowExceptionForHR(result);
        }
        finally
        {
            Marshal.ReleaseComObject(sample);
            Marshal.ReleaseComObject(buffer);
        }
        Drain(decoder);
    }

    /// <summary>Saca los cuadros que el decodificador ya tenga listos.</summary>
    private void Drain(ITransform decoder)
    {
        for (var turns = 0; turns < 64; turns++)
        {
            Marshal.ThrowExceptionForHR(decoder.GetOutputStreamInfo(0, out var info));
            var theirs = (info.Flags & (ProvidesSamples | CanProvideSamples)) != 0;
            ISample? sample = null;
            IBuffer? room = null;
            var data = new OutputData();
            try
            {
                if (!theirs)
                {
                    Marshal.ThrowExceptionForHR(MFCreateSample(out sample));
                    Marshal.ThrowExceptionForHR(MFCreateMemoryBuffer(Math.Max(info.Size, 1), out room));
                    sample.AddBuffer(room);
                    data.Sample = Marshal.GetComInterfaceForObject(sample, typeof(ISample));
                }
                var result = decoder.ProcessOutput(0, 1, ref data, out _);
                if (data.Events != IntPtr.Zero)
                {
                    Marshal.Release(data.Events);
                }
                if (result == NeedMoreInput)
                {
                    return;
                }
                if (result == StreamChange)
                {
                    Output(decoder);        // ya sabe el tamaño de verdad
                    continue;
                }
                Marshal.ThrowExceptionForHR(result);
                if (theirs && data.Sample != IntPtr.Zero)
                {
                    sample = (ISample)Marshal.GetObjectForIUnknown(data.Sample);
                }
                if (sample is not null)
                {
                    Show(sample);
                }
            }
            finally
            {
                if (data.Sample != IntPtr.Zero) Marshal.Release(data.Sample);
                if (room is not null) Marshal.ReleaseComObject(room);
                if (sample is not null) Marshal.ReleaseComObject(sample);
            }
        }
    }

    private void Show(ISample sample)
    {
        if (_width is < 1 or > MaxSide || _rows is < 1 or > MaxSide || _stride < _width)
        {
            throw new InvalidDataException("The video says an impossible size");
        }
        sample.ConvertToContiguousBuffer(out var buffer);
        try
        {
            buffer.Lock(out var bytes, out _, out var length);
            try
            {
                var needed = _stride * _rows + _stride * ((_rows + 1) / 2);
                if (length < needed)
                {
                    throw new InvalidDataException("The frame is shorter than it says");
                }
                var frame = new byte[needed];
                Marshal.Copy(bytes, frame, 0, needed);
                _shown(new Frame(frame, _stride, _rows, _width, _height));
            }
            finally
            {
                buffer.Unlock();
            }
        }
        finally
        {
            Marshal.ReleaseComObject(buffer);
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct StreamInfo
    {
        public int Flags, Size, Alignment;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct OutputData
    {
        public int Stream;
        public IntPtr Sample;
        public int Status;
        public IntPtr Events;
    }

    [DllImport("mfplat.dll")]
    private static extern int MFStartup(int version, int flags);

    [DllImport("mfplat.dll")]
    private static extern int MFShutdown();

    [DllImport("mfplat.dll")]
    private static extern int MFCreateMediaType(out IAttributes type);

    [DllImport("mfplat.dll")]
    private static extern int MFCreateSample(out ISample sample);

    [DllImport("mfplat.dll")]
    private static extern int MFCreateMemoryBuffer(int most, out IBuffer buffer);

    // Las interfaces de Windows, con sus funciones en su orden: las que no se usan solo guardan el sitio.
    [ComImport, Guid("2cd2d921-c447-44a7-a13c-4adabfc247e3"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IAttributes
    {
        void Unused0();
        void Unused1();
        void Unused2();
        void Unused3();
        [PreserveSig] int GetUINT32(in Guid key, out int value);
        [PreserveSig] int GetUINT64(in Guid key, out ulong value);
        void Unused6();
        [PreserveSig] int GetGUID(in Guid key, out Guid value);
        void Unused8();
        void Unused9();
        void Unused10();
        void Unused11();
        [PreserveSig] int GetBlob(in Guid key, [Out, MarshalAs(UnmanagedType.LPArray, SizeParamIndex = 2)] byte[] value, int size, out int got);
        void Unused13();
        void Unused14();
        void Unused15();
        void Unused16();
        void Unused17();
        void SetUINT32(in Guid key, int value);
        void Unused19();
        void Unused20();
        void SetGUID(in Guid key, in Guid value);
    }

    [ComImport, Guid("bf94c121-5b05-4e6f-8000-ba598961414d"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ITransform
    {
        void Unused0();
        void Unused1();
        void Unused2();
        void Unused3();
        [PreserveSig] int GetOutputStreamInfo(int stream, out StreamInfo info);
        [PreserveSig] int GetAttributes(out IAttributes? attributes);
        void Unused6();
        void Unused7();
        void Unused8();
        void Unused9();
        void Unused10();
        [PreserveSig] int GetOutputAvailableType(int stream, int index, out IAttributes? type);
        [PreserveSig] int SetInputType(int stream, IAttributes type, int flags);
        [PreserveSig] int SetOutputType(int stream, IAttributes type, int flags);
        void Unused14();
        void Unused15();
        void Unused16();
        void Unused17();
        void Unused18();
        void Unused19();
        [PreserveSig] int ProcessMessage(int message, IntPtr value);
        [PreserveSig] int ProcessInput(int stream, ISample sample, int flags);
        [PreserveSig] int ProcessOutput(int flags, int count, ref OutputData data, out int status);
    }

    [ComImport, Guid("c40a00f2-b93a-4d80-ae8c-5a1c634f58e4"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ISample
    {
        void Unused0();
        void Unused1();
        void Unused2();
        void Unused3();
        void Unused4();
        void Unused5();
        void Unused6();
        void Unused7();
        void Unused8();
        void Unused9();
        void Unused10();
        void Unused11();
        void Unused12();
        void Unused13();
        void Unused14();
        void Unused15();
        void Unused16();
        void Unused17();
        void Unused18();
        void Unused19();
        void Unused20();
        void Unused21();
        void Unused22();
        void Unused23();
        void Unused24();
        void Unused25();
        void Unused26();
        void Unused27();
        void Unused28();
        void Unused29();
        void GetSampleFlags(out int flags);
        void SetSampleFlags(int flags);
        void GetSampleTime(out long time);
        void SetSampleTime(long time);
        void GetSampleDuration(out long duration);
        void SetSampleDuration(long duration);
        void GetBufferCount(out int count);
        void GetBufferByIndex(int index, out IBuffer buffer);
        void ConvertToContiguousBuffer(out IBuffer buffer);
        void AddBuffer(IBuffer buffer);
    }

    [ComImport, Guid("045fa593-8799-42b8-bc8d-8968c6453507"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IBuffer
    {
        void Lock(out IntPtr bytes, out int most, out int length);
        void Unlock();
        void GetCurrentLength(out int length);
        void SetCurrentLength(int length);
    }
}
