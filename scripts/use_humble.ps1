# Dot-source in a dedicated PowerShell terminal. No machine-wide changes.
param([string]$Prefix = "$env:LOCALAPPDATA\Temp\zzx-humble")

if (!(Test-Path -LiteralPath "$Prefix\Library\bin\ros2.exe")) {
    throw "Missing RoboStack environment at $Prefix. See README.md."
}
# Isolate ROS DLLs from other Python/Conda installations in this terminal.
$env:PATH = "$Prefix;$Prefix\Library\bin;$Prefix\Scripts;$env:SystemRoot\system32;$env:SystemRoot;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
$env:CONDA_PREFIX = $Prefix
$env:PYTHONPATH = ""
$env:AMENT_PREFIX_PATH = "$Prefix\Library"
$env:ROS_DISTRO = "humble"
$env:ROS_VERSION = "2"
$env:RMW_IMPLEMENTATION = "rmw_cyclonedds_cpp"
$env:ROS_LOCALHOST_ONLY = "1"
$env:ROS_DOMAIN_ID = "71"
