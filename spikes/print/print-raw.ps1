param(
    [Parameter(Mandatory = $true)]
    [string]$BytesPath,

    [string]$PrinterName,
    [string]$JobName = "anota.aqui comanda",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $BytesPath)) {
    throw "arquivo de bytes nao encontrado: $BytesPath"
}

$bytes = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $BytesPath).Path)
if ($bytes.Length -lt 2 -or $bytes[0] -ne 0x1B -or $bytes[1] -ne 0x40) {
    throw "payload nao parece ESC/POS (nao comeca com ESC @)"
}

if (-not $PrinterName -or $DryRun) {
    [pscustomobject]@{
        mode   = "dry_run"
        bytes  = $bytes.Length
        sha256 = (Get-FileHash -LiteralPath $BytesPath -Algorithm SHA256).Hash
        note   = "informe -PrinterName para enviar ao spooler"
    } | ConvertTo-Json
    exit 0
}

$source = @"
using System;
using System.Runtime.InteropServices;

public static class RawPrinter
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct DOC_INFO_1
    {
        [MarshalAs(UnmanagedType.LPWStr)] public string pDocName;
        [MarshalAs(UnmanagedType.LPWStr)] public string pOutputFile;
        [MarshalAs(UnmanagedType.LPWStr)] public string pDatatype;
    }

    [DllImport("winspool.drv", EntryPoint = "OpenPrinterW", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern bool OpenPrinter(string src, out IntPtr hPrinter, IntPtr pd);

    [DllImport("winspool.drv", EntryPoint = "ClosePrinter", SetLastError = true)]
    public static extern bool ClosePrinter(IntPtr hPrinter);

    [DllImport("winspool.drv", EntryPoint = "StartDocPrinterW", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern int StartDocPrinter(IntPtr hPrinter, int level, ref DOC_INFO_1 di);

    [DllImport("winspool.drv", EntryPoint = "EndDocPrinter", SetLastError = true)]
    public static extern bool EndDocPrinter(IntPtr hPrinter);

    [DllImport("winspool.drv", EntryPoint = "StartPagePrinter", SetLastError = true)]
    public static extern bool StartPagePrinter(IntPtr hPrinter);

    [DllImport("winspool.drv", EntryPoint = "EndPagePrinter", SetLastError = true)]
    public static extern bool EndPagePrinter(IntPtr hPrinter);

    [DllImport("winspool.drv", EntryPoint = "WritePrinter", SetLastError = true)]
    public static extern bool WritePrinter(IntPtr hPrinter, byte[] pBytes, int dwCount, out int dwWritten);

    public static int Send(string printer, string docName, byte[] data)
    {
        IntPtr h;
        if (!OpenPrinter(printer, out h, IntPtr.Zero))
            throw new Exception("OpenPrinter falhou: " + Marshal.GetLastWin32Error());

        try
        {
            var di = new DOC_INFO_1 { pDocName = docName, pDatatype = "RAW", pOutputFile = null };
            int job = StartDocPrinter(h, 1, ref di);
            if (job == 0)
                throw new Exception("StartDocPrinter falhou: " + Marshal.GetLastWin32Error());

            try
            {
                if (!StartPagePrinter(h))
                    throw new Exception("StartPagePrinter falhou: " + Marshal.GetLastWin32Error());

                try
                {
                    int written;
                    if (!WritePrinter(h, data, data.Length, out written))
                        throw new Exception("WritePrinter falhou: " + Marshal.GetLastWin32Error());
                    if (written != data.Length)
                        throw new Exception("escrita parcial: " + written + "/" + data.Length);
                }
                finally { EndPagePrinter(h); }
            }
            finally { EndDocPrinter(h); }

            return job;
        }
        finally { ClosePrinter(h); }
    }
}
"@

if (-not ("RawPrinter" -as [type])) {
    Add-Type -TypeDefinition $source -Language CSharp | Out-Null
}

$jobId = [RawPrinter]::Send($PrinterName, $JobName, $bytes)

[pscustomobject]@{
    mode    = "spooled"
    printer = $PrinterName
    job_id  = $jobId
    bytes   = $bytes.Length
    sha256  = (Get-FileHash -LiteralPath $BytesPath -Algorithm SHA256).Hash
} | ConvertTo-Json
