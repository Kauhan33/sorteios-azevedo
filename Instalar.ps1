<#
  Instalar.ps1 - prepara o Sorteios Azevedo neste computador.

  - Cria o ambiente Python (.venv) se não existir e instala as dependências.
  - Cria o atalho "Sorteios Azevedo" (com o ícone da Azevedo) nesta pasta.
  - Com -AreaDeTrabalho, cria também o atalho na Área de Trabalho.

  Uso:  powershell -ExecutionPolicy Bypass -File .\Instalar.ps1 [-AreaDeTrabalho]
#>
param([switch]$AreaDeTrabalho)
$ErrorActionPreference = 'Stop'

$raiz = $PSScriptRoot
$venv = Join-Path $raiz '.venv'
$py   = Join-Path $venv 'Scripts\python.exe'
$pyw  = Join-Path $venv 'Scripts\pythonw.exe'

if (-not (Test-Path $py)) {
    Write-Host 'Criando o ambiente Python (.venv)...'
    if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv $venv } else { & python -m venv $venv }
}
Write-Host 'Instalando/atualizando dependências...'
& $py -m pip install --disable-pip-version-check -q -r (Join-Path $raiz 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar as dependências.' }

function New-AtalhoSorteios([string]$destino) {
    $ws = New-Object -ComObject WScript.Shell
    $a = $ws.CreateShortcut($destino)
    $a.TargetPath = $pyw
    $a.Arguments = '"' + (Join-Path $raiz 'app\main.py') + '"'
    $a.WorkingDirectory = $raiz
    $a.IconLocation = (Join-Path $raiz 'app\assets\icone.ico') + ',0'
    $a.Description = 'Sorteios Azevedo - Azevedo Contábil'
    $a.Save()
    Write-Host "Atalho criado: $destino"
}

New-AtalhoSorteios (Join-Path $raiz 'Sorteios Azevedo.lnk')
if ($AreaDeTrabalho) {
    New-AtalhoSorteios (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Sorteios Azevedo.lnk')
}
Write-Host 'Pronto. Abra pelo atalho "Sorteios Azevedo".'
