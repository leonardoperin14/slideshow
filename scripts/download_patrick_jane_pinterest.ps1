$ErrorActionPreference = 'Stop'

$target = Join-Path (Get-Location) 'banco de imagems\patrick-jane-pinterest'
New-Item -ItemType Directory -Force -Path $target | Out-Null

$pinUrls = @(
  'https://www.pinterest.com/pin/the-mentalist--500181102347986589/',
  'https://in.pinterest.com/pin/patrick-jane-3--1005991635503753609/',
  'https://au.pinterest.com/pin/the-mentalist-in-2025--124693483426435090/',
  'https://uk.pinterest.com/pin/the-mentalist--799248265112204441/',
  'https://uk.pinterest.com/pin/patrick-jane-in-2025--607915649738275186/',
  'https://br.pinterest.com/pin/618611698862189550/',
  'https://au.pinterest.com/pin/mentalista-in-2025--754141900140217705/',
  'https://uk.pinterest.com/pin/the-mentalist--788904059714199402/',
  'https://uk.pinterest.com/pin/patrick-jane--79094537194735917/',
  'https://in.pinterest.com/pin/1022669027893049797/',
  'https://in.pinterest.com/pin/921267667521296460/',
  'https://uk.pinterest.com/pin/el-mentalista--475200198197680062/',
  'https://dk.pinterest.com/pin/549509592007067211/',
  'https://uk.pinterest.com/pin/rb-shared-a-post-on-instagram-thementalist-simonbaker-patrickjane-follow-their-account-to-see-43-posts--788904059721281053/',
  'https://www.pinterest.com/pin/the-mentalist--769693392572464679/',
  'https://de.pinterest.com/pin/654640495811307484/',
  'https://in.pinterest.com/pin/788904059712128073/',
  'https://uk.pinterest.com/pin/patrick-jane-simon-baker--150729918771908062/',
  'https://nz.pinterest.com/pin/513340057548884381/',
  'https://jp.pinterest.com/pin/695313629951190204/',
  'https://www.pinterest.com/pin/mentalistfan--23925441765830309/',
  'https://sk.pinterest.com/pin/976014550498722785/',
  'https://au.pinterest.com/pin/183803228525827349/',
  'https://ru.pinterest.com/pin/59391288832876544/'
)

$headers = @{
  'User-Agent' = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36'
  'Accept-Language' = 'en-US,en;q=0.9'
}

$records = [System.Collections.Generic.List[object]]::new()
$hashes = @{}
$number = 0

foreach ($pin in $pinUrls) {
  if ($records.Count -ge 20) { break }

  try {
    $page = Invoke-WebRequest -Uri $pin -Headers $headers -MaximumRedirection 5 -UseBasicParsing
    $html = $page.Content
    $titleMatch = [regex]::Match($html, '(?is)<title[^>]*>(.*?)</title>')
    $title = if ($titleMatch.Success) { [System.Net.WebUtility]::HtmlDecode($titleMatch.Groups[1].Value.Trim()) } else { '' }
    $imageMatch = [regex]::Match($html, '(?is)<meta[^>]+content=["'']([^"'']+)["''][^>]+(?:property|name)=["'']og:image["'']')

    if (-not $imageMatch.Success) {
      Write-Host "SEM IMAGEM`t$pin"
      continue
    }

    $thumbnailUrl = [System.Net.WebUtility]::HtmlDecode($imageMatch.Groups[1].Value)
    $originalUrl = $thumbnailUrl -replace '/(?:30x30_RS|236x|236x_1|474x|564x|600x|736x|100x100_RS)/', '/originals/'
    $pinIdMatch = [regex]::Match($pin, '(\d+)/?$')
    $pinId = if ($pinIdMatch.Success) { $pinIdMatch.Groups[1].Value } else { [guid]::NewGuid().ToString('N').Substring(0, 8) }
    $temporaryFile = Join-Path $target ("_tmp_$pinId")
    $downloadedUrl = $null

    foreach ($candidate in @($originalUrl, $thumbnailUrl) | Select-Object -Unique) {
      try {
        Invoke-WebRequest -Uri $candidate -Headers $headers -MaximumRedirection 5 -UseBasicParsing -OutFile $temporaryFile
        if ((Get-Item $temporaryFile).Length -gt 5000) {
          $downloadedUrl = $candidate
          break
        }
      } catch { }
    }

    if (-not $downloadedUrl) {
      if (Test-Path $temporaryFile) { Remove-Item -LiteralPath $temporaryFile -Force }
      Write-Host "FALHA DOWNLOAD`t$pin"
      continue
    }

    $hash = (Get-FileHash -LiteralPath $temporaryFile -Algorithm SHA256).Hash
    if ($hashes.ContainsKey($hash)) {
      Remove-Item -LiteralPath $temporaryFile -Force
      Write-Host "DUPLICATA`t$pin"
      continue
    }

    $extension = '.jpg'
    if ($downloadedUrl -match '\.png(?:\?|$)') { $extension = '.png' }
    elseif ($downloadedUrl -match '\.webp(?:\?|$)') { $extension = '.webp' }
    elseif ($downloadedUrl -match '\.gif(?:\?|$)') { $extension = '.gif' }

    $number++
    $fileName = 'patrick-jane-{0:D2}-{1}{2}' -f $number, $pinId, $extension
    $destination = Join-Path $target $fileName
    Move-Item -LiteralPath $temporaryFile -Destination $destination -Force
    $hashes[$hash] = $fileName
    $records.Add([pscustomobject]@{
      index = $number
      file = $fileName
      pin_url = $pin
      image_url = $downloadedUrl
      title = $title
      sha256 = $hash
    })
    Write-Host ("OK {0}/20`t{1}" -f $number, $fileName)
    Start-Sleep -Milliseconds 250
  } catch {
    Write-Host "ERRO`t$pin`t$($_.Exception.Message)"
  }
}

$records | Export-Csv -LiteralPath (Join-Path $target 'sources.csv') -NoTypeInformation -Encoding UTF8
[pscustomobject]@{
  downloaded = $records.Count
  folder = $target
  manifest = Join-Path $target 'sources.csv'
} | ConvertTo-Json -Compress
