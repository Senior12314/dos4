# CloudNord Protection - Windows Installation Script
# PowerShell script for Windows installation

param(
    [string]$InstallPath = "C:\CloudNord-Protection",
    [switch]$SkipFirewall = $false
)

# Colors for output
$Red = "Red"
$Green = "Green"
$Yellow = "Yellow"
$Blue = "Blue"

function Write-Log {
    param([string]$Message, [string]$Color = "White")
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Write-Host "[$timestamp] $Message" -ForegroundColor $Color
}

function Write-Error-Log {
    param([string]$Message)
    Write-Log "ERROR: $Message" $Red
    exit 1
}

function Write-Warning-Log {
    param([string]$Message)
    Write-Log "WARNING: $Message" $Yellow
}

function Write-Info-Log {
    param([string]$Message)
    Write-Log "INFO: $Message" $Blue
}

# Check if running as administrator
function Test-Administrator {
    $currentUser = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($currentUser)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Check system requirements
function Test-SystemRequirements {
    Write-Log "Checking system requirements..." $Green
    
    # Check Windows version
    $osVersion = [System.Environment]::OSVersion.Version
    if ($osVersion.Major -lt 10) {
        Write-Error-Log "Windows 10 or later is required"
    }
    
    # Check PowerShell version
    if ($PSVersionTable.PSVersion.Major -lt 5) {
        Write-Error-Log "PowerShell 5.0 or later is required"
    }
    
    # Check available memory
    $memory = Get-WmiObject -Class Win32_ComputerSystem
    $memoryGB = [math]::Round($memory.TotalPhysicalMemory / 1GB, 2)
    if ($memoryGB -lt 2) {
        Write-Warning-Log "System has less than 2GB RAM. Performance may be affected."
    }
    
    # Check disk space
    $disk = Get-WmiObject -Class Win32_LogicalDisk -Filter "DeviceID='C:'"
    $freeSpaceGB = [math]::Round($disk.FreeSpace / 1GB, 2)
    if ($freeSpaceGB -lt 1) {
        Write-Warning-Log "Less than 1GB disk space available. Installation may fail."
    }
    
    Write-Info-Log "System requirements check completed"
}

# Install Python and dependencies
function Install-PythonDependencies {
    Write-Log "Installing Python dependencies..." $Green
    
    # Check if Python is installed
    try {
        $pythonVersion = python --version 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Error-Log "Python is not installed. Please install Python 3.8+ from https://python.org"
        }
        Write-Info-Log "Python version: $pythonVersion"
    }
    catch {
        Write-Error-Log "Python is not installed. Please install Python 3.8+ from https://python.org"
    }
    
    # Install pip packages
    Write-Info-Log "Installing Python packages..."
    pip install -r requirements.txt
    
    if ($LASTEXITCODE -ne 0) {
        Write-Error-Log "Failed to install Python dependencies"
    }
    
    Write-Info-Log "Python dependencies installed successfully"
}

# Configure Windows Firewall
function Set-WindowsFirewall {
    if ($SkipFirewall) {
        Write-Info-Log "Skipping Windows Firewall configuration"
        return
    }
    
    Write-Log "Configuring Windows Firewall..." $Green
    
    try {
        # Allow web interface port
        New-NetFirewallRule -DisplayName "CloudNord Web Interface" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow -ErrorAction SilentlyContinue
        
        # Allow Minecraft proxy ports
        for ($port = 25565; $port -le 25575; $port++) {
            New-NetFirewallRule -DisplayName "CloudNord Minecraft Proxy $port" -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow -ErrorAction SilentlyContinue
        }
        
        Write-Info-Log "Windows Firewall rules created"
    }
    catch {
        Write-Warning-Log "Failed to configure Windows Firewall: $($_.Exception.Message)"
    }
}

# Create installation directory
function New-InstallationDirectory {
    Write-Log "Creating installation directory..." $Green
    
    if (Test-Path $InstallPath) {
        Write-Warning-Log "Installation directory already exists: $InstallPath"
    } else {
        New-Item -ItemType Directory -Path $InstallPath -Force | Out-Null
        Write-Info-Log "Created installation directory: $InstallPath"
    }
}

# Create configuration files
function New-ConfigurationFiles {
    Write-Log "Creating configuration files..." $Green
    
    # Main configuration
    $config = @{
        proxy_port = 25565
        web_port = 8080
        servers = @{}
        protection = @{
            max_connections_per_ip = 10
            rate_limit_per_minute = 100
            auto_block_threshold = 50
        }
    }
    
    $config | ConvertTo-Json -Depth 3 | Out-File -FilePath "$InstallPath\config.json" -Encoding UTF8
    
    # Firewall configuration
    $firewallConfig = @{
        default_policy = "deny"
        allowed_ports = @(22, 80, 443, 8080, 25565)
        rate_limits = @{
            max_connections_per_ip = 10
            max_connections_per_minute = 100
            block_duration_minutes = 60
        }
        ddos_protection = @{
            enabled = $true
            threshold_connections = 50
            threshold_packets_per_second = 1000
            auto_block = $true
        }
        whitelist = @()
        blacklist = @()
    }
    
    $firewallConfig | ConvertTo-Json -Depth 3 | Out-File -FilePath "$InstallPath\firewall_config.json" -Encoding UTF8
    
    Write-Info-Log "Configuration files created"
}

# Create management scripts
function New-ManagementScripts {
    Write-Log "Creating management scripts..." $Green
    
    # Start script
    $startScript = @"
@echo off
echo Starting CloudNord Protection...
cd /d "$InstallPath"
python proxy_server.py
pause
"@
    $startScript | Out-File -FilePath "$InstallPath\start.bat" -Encoding ASCII
    
    # Stop script
    $stopScript = @"
@echo off
echo Stopping CloudNord Protection...
taskkill /f /im python.exe /fi "WINDOWTITLE eq CloudNord Protection*"
echo Service stopped.
pause
"@
    $stopScript | Out-File -FilePath "$InstallPath\stop.bat" -Encoding ASCII
    
    # Status script
    $statusScript = @"
@echo off
echo CloudNord Protection Status:
echo.
tasklist /fi "imagename eq python.exe" /fo table
echo.
echo Active Network Connections:
netstat -an | findstr ESTABLISHED | find /c /v ""
echo.
pause
"@
    $statusScript | Out-File -FilePath "$InstallPath\status.bat" -Encoding ASCII
    
    # Install script
    $installScript = @"
@echo off
echo Installing CloudNord Protection...
powershell -ExecutionPolicy Bypass -File "$InstallPath\install_windows.ps1"
pause
"@
    $installScript | Out-File -FilePath "$InstallPath\install.bat" -Encoding ASCII
    
    Write-Info-Log "Management scripts created"
}

# Create Windows Service
function New-WindowsService {
    Write-Log "Creating Windows Service..." $Green
    
    $serviceScript = @"
import win32serviceutil
import win32service
import win32event
import servicemanager
import sys
import os

class CloudNordProtectionService(win32serviceutil.ServiceFramework):
    _svc_name_ = "CloudNordProtection"
    _svc_display_name_ = "CloudNord Protection"
    _svc_description_ = "Minecraft DDoS Protection Service"

    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
        self.is_running = True

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.hWaitStop)
        self.is_running = False

    def SvcDoRun(self):
        servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                            servicemanager.PYS_SERVICE_STARTED,
                            (self._svc_name_, ''))
        self.main()

    def main(self):
        # Change to installation directory
        os.chdir(r'$InstallPath')
        
        # Import and run the proxy server
        import proxy_server
        import asyncio
        
        try:
            asyncio.run(proxy_server.main())
        except Exception as e:
            servicemanager.LogErrorMsg(f"Service error: {e}")

if __name__ == '__main__':
    win32serviceutil.HandleCommandLine(CloudNordProtectionService)
"@
    
    $serviceScript | Out-File -FilePath "$InstallPath\service.py" -Encoding UTF8
    
    # Install service script
    $installServiceScript = @"
@echo off
echo Installing CloudNord Protection as Windows Service...
cd /d "$InstallPath"
python service.py install
python service.py start
echo Service installed and started.
pause
"@
    $installServiceScript | Out-File -FilePath "$InstallPath\install_service.bat" -Encoding ASCII
    
    Write-Info-Log "Windows Service scripts created"
}

# Create web directory
function New-WebDirectory {
    Write-Log "Creating web interface directory..." $Green
    
    $webPath = "$InstallPath\web"
    if (!(Test-Path $webPath)) {
        New-Item -ItemType Directory -Path $webPath -Force | Out-Null
    }
    
    # Create a simple index page
    $indexHtml = @"
<!DOCTYPE html>
<html>
<head>
    <title>CloudNord Protection</title>
    <meta http-equiv="refresh" content="0; url=http://localhost:8080">
</head>
<body>
    <p>Redirecting to CloudNord Protection Dashboard...</p>
    <p>If you are not redirected automatically, <a href="http://localhost:8080">click here</a>.</p>
</body>
</html>
"@
    
    $indexHtml | Out-File -FilePath "$webPath\index.html" -Encoding UTF8
    
    Write-Info-Log "Web directory created"
}

# Copy application files
function Copy-ApplicationFiles {
    Write-Log "Installing application files..." $Green
    
    # Copy Python files
    Copy-Item "proxy_server.py" "$InstallPath\" -Force
    Copy-Item "firewall_manager.py" "$InstallPath\" -Force
    Copy-Item "requirements.txt" "$InstallPath\" -Force
    
    Write-Info-Log "Application files copied"
}

# Create desktop shortcut
function New-DesktopShortcut {
    Write-Log "Creating desktop shortcut..." $Green
    
    $WshShell = New-Object -comObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut("$env:USERPROFILE\Desktop\CloudNord Protection.lnk")
    $Shortcut.TargetPath = "$InstallPath\start.bat"
    $Shortcut.WorkingDirectory = "$InstallPath"
    $Shortcut.Description = "CloudNord Protection - Minecraft DDoS Protection"
    $Shortcut.Save()
    
    Write-Info-Log "Desktop shortcut created"
}

# Final setup and start
function Start-CloudNordProtection {
    Write-Log "Starting CloudNord Protection..." $Green
    
    # Start the service
    Set-Location $InstallPath
    Start-Process python -ArgumentList "proxy_server.py" -WindowStyle Hidden
    
    # Wait a moment for service to start
    Start-Sleep -Seconds 5
    
    # Check if service is running
    $process = Get-Process python -ErrorAction SilentlyContinue
    if ($process) {
        Write-Log "CloudNord Protection started successfully!" $Green
    } else {
        Write-Warning-Log "CloudNord Protection may not have started properly"
    }
    
    # Show access information
    Write-Log "Installation completed successfully!" $Green
    Write-Host ""
    Write-Host "=== CloudNord Protection Installation Complete ===" -ForegroundColor Green
    Write-Host ""
    Write-Host "Web Interface: http://localhost:8080" -ForegroundColor Blue
    Write-Host "Installation Path: $InstallPath" -ForegroundColor Blue
    Write-Host "Management Scripts: $InstallPath\" -ForegroundColor Blue
    Write-Host ""
    Write-Host "Next Steps:" -ForegroundColor Yellow
    Write-Host "1. Open the web interface to add your Minecraft servers"
    Write-Host "2. Configure your Minecraft clients to connect to the proxy IP and ports"
    Write-Host "3. Monitor the protection status through the web interface"
    Write-Host ""
    Write-Host "Your Minecraft servers are now protected!" -ForegroundColor Green
}

# Main installation function
function Main {
    Write-Log "Starting CloudNord Protection installation..." $Green
    
    if (!(Test-Administrator)) {
        Write-Error-Log "This script must be run as Administrator"
    }
    
    Test-SystemRequirements
    Install-PythonDependencies
    New-InstallationDirectory
    New-ConfigurationFiles
    New-ManagementScripts
    New-WindowsService
    New-WebDirectory
    Copy-ApplicationFiles
    Set-WindowsFirewall
    New-DesktopShortcut
    Start-CloudNordProtection
}

# Run main function
Main
