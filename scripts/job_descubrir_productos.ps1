# Job periódico (mensual): rastreo completo de siempre, para los 8 comercios. Descubre
# productos nuevos; los ya conocidos se saltean acá (eso lo cubre el modo "actualizar precios",
# job_actualizar_precios.ps1, lun/mié/vie). Pensado para el Programador de tareas de Windows.
#
# El Programador de tareas de este equipo no admite un disparador "Mensual" nativo desde
# PowerShell (New-ScheduledTaskTrigger no lo soporta acá) -- la tarea se registra con un
# disparador DIARIO y este script corta solo si hoy no es el día 4 del mes.
#
# Si Docker Desktop no está prendido justo a la hora del disparo, la tarea antes "tenía éxito"
# para Windows aunque el comando de Docker nunca llegó a correr. Ahora, si Docker no responde,
# el script lo prende solo y espera hasta 10 minutos a que esté listo antes de darse por vencido.
#
# La compu se suspendió sola durante una corrida del job de precios (30/9, "Modern Standby" por
# Idle Timeout) aunque la suspensión por inactividad estaba en 0 (powercfg) -- en Windows 11 con
# Modern Standby (S0) ese valor clásico no siempre alcanza. En vez de pelear con la configuración
# global de energía, el script le pide directo a Windows (SetThreadExecutionState, la misma API
# que usa un reproductor de video) que no deje entrar al sistema en espera mientras esté corriendo.
#
# El 2/10 la tarea despertó bien a la compu (WakeToRun) pero Docker Desktop arrancó de cero y
# "docker info" respondió antes de que el contenedor "web" llegara a levantarse -- el exec falló
# con "service web is not running". Por eso ahora se corre "docker compose up -d --wait" antes
# del exec, que espera de verdad a que los contenedores estén arriba (no solo a que el motor
# de Docker responda).

if ((Get-Date).Day -ne 4) {
    exit 0
}

$ErrorActionPreference = "Continue"
$proyecto = "C:\Users\Asus\Documents\1 Tecnicatura en CS de datos e IA\1\PRACTICA I\proy_MercosurIndex"
$logDir = Join-Path $proyecto "scripts\logs"
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
$logFile = Join-Path $logDir ("descubrir_productos_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date))

Start-Transcript -Path $logFile -Append
Set-Location $proyecto

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class MantenerDespierto {
    [DllImport("kernel32.dll", CharSet = CharSet.Auto, SetLastError = true)]
    public static extern uint SetThreadExecutionState(uint esFlags);
}
"@
# [uint32]0x80000000 falla en Windows PowerShell 5.1 (el literal hex se parsea como Int32 con
# signo y desborda antes de castear) -- se arma con Convert.ToUInt32 en cambio.
$ES_CONTINUOUS = [Convert]::ToUInt32("80000000", 16)
$ES_SYSTEM_REQUIRED = [Convert]::ToUInt32("00000001", 16)
$ES_AWAYMODE_REQUIRED = [Convert]::ToUInt32("00000040", 16)
[MantenerDespierto]::SetThreadExecutionState($ES_CONTINUOUS -bor $ES_SYSTEM_REQUIRED -bor $ES_AWAYMODE_REQUIRED) | Out-Null

Write-Output "=== $(Get-Date) - descubrir productos nuevos (mensual) ==="

function Test-DockerListo {
    docker info *> $null
    return $LASTEXITCODE -eq 0
}

if (-not (Test-DockerListo)) {
    Write-Output "Docker no responde, lo prendo..."
    $dockerPath = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    if (Test-Path $dockerPath) {
        Start-Process $dockerPath
    } else {
        Write-Output "No se encontró Docker Desktop en la ruta esperada."
    }
    $limite = (Get-Date).AddMinutes(10)
    while ((Get-Date) -lt $limite -and -not (Test-DockerListo)) {
        Start-Sleep -Seconds 10
    }
}

if (Test-DockerListo) {
    Write-Output "Docker listo, levantando los contenedores..."
    docker compose up -d --wait
    Write-Output "Contenedores arriba, corriendo run_scraping..."
    docker compose exec -T web python manage.py run_scraping
} else {
    Write-Output "Docker no se pudo levantar en 10 minutos. Se cancela esta corrida."
}

Write-Output "=== $(Get-Date) - terminado ==="

[MantenerDespierto]::SetThreadExecutionState($ES_CONTINUOUS) | Out-Null  # vuelve a permitir que el sistema duerma normal

Stop-Transcript
