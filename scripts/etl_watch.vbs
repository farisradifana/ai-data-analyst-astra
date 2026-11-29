' Started by the Task Scheduler entry "Astra Raw-Data Watch" (scripts\register_daily_task.ps1 -Watch).
' Runs scripts\daily_etl.ps1 -IfChanged with no console window and returns its exit code.
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
job = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "daily_etl.ps1")
If Not fso.FileExists(job) Then WScript.Quit 1
ps = shell.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\WindowsPowerShell\v1.0\powershell.exe"
WScript.Quit shell.Run("""" & ps & """ -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & job & """ -IfChanged", 0, True)
