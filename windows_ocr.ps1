# Распознавание текста встроенным Windows OCR (Windows.Media.Ocr).
# Вызывается из compare_ocr.py. Ничего не устанавливает.
#
# Параметры: язык (например ru или en-US), сколько раз повторить
# и файл со списком картинок (по одному пути в строке, UTF-8).
# Время каждого распознавания меряется здесь же, чтобы не считать
# запуск самого PowerShell.
# Ответ: JSON-список {file, text, times_ms, error}.

param(
    [string]$Language = "en-US",
    [int]$Repeats = 3,
    [string]$ListFile
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]

# Windows-функции асинхронные: ждём их результат через .NET Task.
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]

function Wait-Async($operation, [Type]$resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $task.Wait() | Out-Null
    return $task.Result
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($Language))
if ($null -eq $engine) {
    @(@{ file = ""; text = ""; times_ms = @(); error = "язык $Language не установлен для Windows OCR" }) | ConvertTo-Json -Depth 4 -Compress
    exit
}

$Files = Get-Content -LiteralPath $ListFile -Encoding UTF8 | Where-Object { $_.Trim() -ne "" }
$results = @()
foreach ($line in $Files) {
    $path = [System.IO.Path]::GetFullPath([string]$line)   # Windows хочет путь с обратными слэшами
    try {
        $file = Wait-Async ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $stream = Wait-Async ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $decoder = Wait-Async ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Wait-Async ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $times = @()
        $text = ""
        for ($i = 0; $i -lt $Repeats; $i++) {
            $watch = [System.Diagnostics.Stopwatch]::StartNew()
            $ocr = Wait-Async ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            $watch.Stop()
            $times += [int]$watch.ElapsedMilliseconds
            $text = ($ocr.Lines | ForEach-Object { $_.Text }) -join "`n"
        }
        $stream.Dispose()
        $results += @{ file = $path; text = $text; times_ms = $times; error = "" }
    } catch {
        $results += @{ file = $path; text = ""; times_ms = @(); error = $_.Exception.Message }
    }
}
ConvertTo-Json -InputObject $results -Depth 4 -Compress
