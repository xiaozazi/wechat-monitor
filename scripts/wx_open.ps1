<#
  wx_open.ps1 — 微信 4.x 单条文本发送（通用版）
  默认使用 UI Automation 与窗口消息；-ForceInput 回退到坐标和剪贴板。
  仅发送调用者明确指定的一条消息，不群发、不自动重试。

  用法：
    & .\wx_open.ps1 -NameB64 <base64> -Message '测试消息' -NoSend
    & .\wx_open.ps1 -NameB64 <base64> -Message '测试消息'
  NameB64 是联系人精确名称的 UTF-8 Base64；也可使用 -Name。
  本文件建议以 UTF-8 with BOM 保存，兼容 Windows PowerShell 5.1。
#>
param(
  [string]$Name,
  [string]$NameB64,
  [string]$Message,
  [switch]$NoSend,
  [switch]$ForceInput
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
if ($NameB64) { $Name = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($NameB64)) }
function B64([string]$s) { [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$s)) }
function Emit($obj) { $obj | ConvertTo-Json -Depth 6 -Compress }
$sw = [Diagnostics.Stopwatch]::StartNew()
if (-not $Name) { Emit @{ ok = $false; error = 'NO_NAME' }; exit 1 }

$sig = @'
[DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc cb, IntPtr l);
public delegate bool EnumWindowsProc(IntPtr h, IntPtr l);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
[DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
[DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
public struct POINT { public int X, Y; }
[DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT p);
[DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, int e);
[DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, uint f, int e);
[DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
[DllImport("user32.dll")] public static extern IntPtr SendMessageTimeout(IntPtr h, uint m, IntPtr w, IntPtr l, uint f, uint t, out IntPtr r);
[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(IntPtr h, System.Text.StringBuilder s, int n);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
public struct RECT { public int L, T, R, B; }
[DllImport("shcore.dll")] public static extern int SetProcessDpiAwareness(int v);
'@
Add-Type -Namespace WX -Name Nat -MemberDefinition $sig
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes

try { [void][WX.Nat]::SetProcessDpiAwareness(2) } catch {}

try {
  $weixin = @(Get-Process Weixin -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
  if ($weixin.Count -eq 0) { Emit @{ ok = $false; error = 'NO_WECHAT_PROCESS' }; exit 2 }
  $script:best = [IntPtr]::Zero; $script:bestArea = -1; $script:hid = [IntPtr]::Zero; $script:hidArea = -1
  $cb = [WX.Nat+EnumWindowsProc]{
    param($hw, $lp)
    $p = 0; [void][WX.Nat]::GetWindowThreadProcessId($hw, [ref]$p)
    if ($weixin -contains [int]$p) {
      $cls = New-Object System.Text.StringBuilder 256; [void][WX.Nat]::GetClassName($hw, $cls, 256)
      if ($cls.ToString() -like 'Qt*Window*') {
        $rc = New-Object WX.Nat+RECT; [void][WX.Nat]::GetWindowRect($hw, [ref]$rc)
        $area = ($rc.R - $rc.L) * ($rc.B - $rc.T)
        if ([WX.Nat]::IsWindowVisible($hw)) { if ($area -gt $script:bestArea) { $script:bestArea = $area; $script:best = $hw } }
        elseif ($area -gt $script:hidArea) { $script:hidArea = $area; $script:hid = $hw }
      }
    }
    return $true
  }
  [void][WX.Nat]::EnumWindows($cb, [IntPtr]::Zero)
  $h = if ($script:best -ne [IntPtr]::Zero) { $script:best } else { $script:hid }
  if ($h -eq [IntPtr]::Zero) { Emit @{ ok = $false; error = 'NO_MAIN_WINDOW' }; exit 2 }

  # 锁屏判据：前台窗口为 0 或前台进程是 LockApp/LogonUI
  $fgw = [WX.Nat]::GetForegroundWindow()
  $locked = ($fgw -eq [IntPtr]::Zero)
  if (-not $locked) {
    $lpid = 0; [void][WX.Nat]::GetWindowThreadProcessId($fgw, [ref]$lpid)
    $lname = (Get-Process -Id $lpid -ErrorAction SilentlyContinue).ProcessName
    if ($lname -in @('LogonUI', 'LockApp')) { $locked = $true }
  }

  $wasHidden = -not [WX.Nat]::IsWindowVisible($h)
  $wasIconic = [WX.Nat]::IsIconic($h)
  if ($wasHidden -or $wasIconic) { [void][WX.Nat]::ShowWindow($h, 9); Start-Sleep -Milliseconds 150 }

  $ae = [Windows.Automation.AutomationElement]; $tree = [Windows.Automation.TreeScope]::Descendants
  $w = $ae::FromHandle($h)
  $editCond = New-Object Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [Windows.Automation.ControlType]::Edit)
  $itemCond = New-Object Windows.Automation.PropertyCondition($ae::ControlTypeProperty, [Windows.Automation.ControlType]::ListItem)
  $result = [ordered]@{ ok = $true; contact = $Name; locked = $locked; mode = 'uia' }

  if (-not $ForceInput) {
    # ---------- A. UIA 免输入通道 ----------
    $sb = $null
    for ($i = 0; $i -lt 12; $i++) {
      $sb = $w.FindFirst($tree, (New-Object Windows.Automation.AndCondition($editCond, (New-Object Windows.Automation.PropertyCondition($ae::NameProperty, '搜索')))))
      if ($sb) { break }
      Start-Sleep -Milliseconds 80
    }
    if (-not $sb) { $result.ok = $false; $result.error = 'NO_SEARCHBOX'; Emit $result; exit 3 }
    $svp = $null
    if (-not $sb.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$svp)) { $result.ok = $false; $result.error = 'NO_SEARCH_VALUEPATTERN'; Emit $result; exit 3 }
    $svp.SetValue($Name)
    $tSearch = $sw.ElapsedMilliseconds

    $rows = @()
    for ($j = 0; $j -lt 20; $j++) {
      Start-Sleep -Milliseconds 80
      $rows = @($w.FindAll($tree, $itemCond)) | Where-Object { $_.Current.Name -eq $Name -and $_.Current.BoundingRectangle.Height -ge 48 }
      if ($rows.Count -ge 1) { break }
    }
    $tRows = $sw.ElapsedMilliseconds
    if ($rows.Count -lt 1) { $result.ok = $false; $result.error = 'NO_CONTACT'; Emit $result; exit 4 }
    if ($rows.Count -gt 1) { $result.ok = $false; $result.error = 'AMBIGUOUS'; Emit $result; exit 5 }
    $row = $rows[0]
    $rb = $row.Current.BoundingRectangle
    $result.row = @{ x = [int]($rb.Left + $rb.Width / 2); y = [int]($rb.Top + $rb.Height / 2) }

    if ($Message -and -not $NoSend) {
      $sel = $null
      if (-not $row.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern, [ref]$sel)) { $result.ok = $false; $result.error = 'NO_SELECTIONITEM'; Emit $result; exit 6 }
      $sel.Select()
      $tbCond = New-Object Windows.Automation.PropertyCondition($ae::ClassNameProperty, 'mmui::ChatTitleBarMasterView')
      $nmCond = New-Object Windows.Automation.PropertyCondition($ae::NameProperty, $Name)
      $titleOk = $false
      for ($k = 0; $k -lt 12; $k++) {
        $tb = $w.FindFirst($tree, $tbCond)
        if ($tb -and @($tb.FindAll($tree, $nmCond)).Count -ge 1) { $titleOk = $true; break }
        Start-Sleep -Milliseconds 60
      }
      if (-not $titleOk) { $result.ok = $false; $result.error = 'TITLE_MISMATCH'; $result.sent = $false; Emit $result; exit 9 }
      $tTitle = $sw.ElapsedMilliseconds

      $clsCond = New-Object Windows.Automation.PropertyCondition($ae::ClassNameProperty, 'mmui::ChatInputField')
      $box = $null
      for ($i = 0; $i -lt 12; $i++) {
        $box = $w.FindFirst($tree, (New-Object Windows.Automation.AndCondition($editCond, $clsCond)))
        if ($box) { break }
        Start-Sleep -Milliseconds 60
      }
      if (-not $box) { $result.ok = $false; $result.error = 'NO_INPUT'; $result.sent = $false; Emit $result; exit 8 }
      $bvp = $null
      if (-not $box.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$bvp)) { $result.ok = $false; $result.error = 'NO_INPUT_VALUEPATTERN'; $result.sent = $false; Emit $result; exit 8 }
      $bvp.SetValue($Message)
      Start-Sleep -Milliseconds 120
      if ([string]::IsNullOrEmpty($bvp.Current.Value)) { $result.ok = $false; $result.error = 'INPUT_EMPTY_ABORT'; $result.sent = $false; Emit $result; exit 6 }
      $tInput = $sw.ElapsedMilliseconds

      [void][WX.Nat]::PostMessage($h, 0x0100, [IntPtr]0x0D, [IntPtr]0x001C0001)
      [void][WX.Nat]::PostMessage($h, 0x0102, [IntPtr]0x0D, [IntPtr]0x001C0001)
      [void][WX.Nat]::PostMessage($h, 0x0101, [IntPtr]0x0D, [IntPtr]0xC01C0001)
      $sentAt = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
      $tSend = $sw.ElapsedMilliseconds

      $cellCond = New-Object Windows.Automation.PropertyCondition($ae::ClassNameProperty, 'mmui::ChatSessionCell')
      $preview = ''
      for ($m = 0; $m -lt 15; $m++) {
        Start-Sleep -Milliseconds 100
        $cell = @($w.FindAll($tree, $cellCond)) | Where-Object { $_.Current.Name -like ($Name + '*') } | Select-Object -First 1
        $preview = if ($cell) { $cell.Current.Name } else { '' }
        if ($preview -like ('*' + $Message + '*')) { break }
      }
      $result.sent = ($preview -like ('*' + $Message + '*'))
      $result.sent_at = $sentAt
      $result.preview_b64 = (B64 $preview)
      $result.t_title_ms = $tTitle; $result.t_input_ms = $tInput; $result.t_send_ms = $tSend
    }
    $result.t_search_ms = $tSearch; $result.t_rows_ms = $tRows
  }
  else {
    # ---------- B. 坐标 + 剪贴板回退 ----------
    $fg = $false
    if ([WX.Nat]::GetForegroundWindow() -eq $h) { $fg = $true }
    else {
      [void][WX.Nat]::SetForegroundWindow($h)
      if ([WX.Nat]::GetForegroundWindow() -eq $h) { $fg = $true }
      else { for ($i = 0; $i -lt 6; $i++) { [WX.Nat]::keybd_event(0x12, 0, 0, 0); [WX.Nat]::keybd_event(0x12, 0, 2, 0); [void][WX.Nat]::SetForegroundWindow($h); Start-Sleep -Milliseconds 50; if ([WX.Nat]::GetForegroundWindow() -eq $h) { $fg = $true; break } } }
    }
    function Click([int]$x, [int]$y) {
      [void][WX.Nat]::SetCursorPos($x, $y); Start-Sleep -Milliseconds 15
      $pt = New-Object WX.Nat+POINT; [void][WX.Nat]::GetCursorPos([ref]$pt)
      if ($pt.X -ne $x -or $pt.Y -ne $y) { return $false }
      [WX.Nat]::mouse_event(2, 0, 0, 0, 0); [WX.Nat]::mouse_event(4, 0, 0, 0, 0); return $true
    }
    function Ctrl([byte]$vk) { [WX.Nat]::keybd_event(0x11, 0, 0, 0); [WX.Nat]::keybd_event($vk, 0, 0, 0); [WX.Nat]::keybd_event($vk, 0, 2, 0); [WX.Nat]::keybd_event(0x11, 0, 2, 0) }
    $result.mode = 'input'
    $rc = New-Object WX.Nat+RECT; [void][WX.Nat]::GetWindowRect($h, [ref]$rc)
    $wxL = $rc.L; $wxT = $rc.T
    if (-not (Click ([int]($wxL + 180)) ([int]($wxT + 56)))) { $result.ok = $false; $result.error = 'CLICK_BLOCKED'; Emit $result; exit 7 }
    Set-Clipboard -Value $Name
    Ctrl 0x41; Ctrl 0x56
    $rows = @()
    for ($j = 0; $j -lt 20; $j++) {
      Start-Sleep -Milliseconds 80
      $rows = @($w.FindAll($tree, $itemCond)) | Where-Object { $_.Current.Name -eq $Name -and $_.Current.BoundingRectangle.Height -ge 48 }
      if ($rows.Count -ge 1) { break }
    }
    if ($rows.Count -lt 1) { $result.ok = $false; $result.error = 'NO_CONTACT'; Emit $result; exit 4 }
    if ($rows.Count -gt 1) { $result.ok = $false; $result.error = 'AMBIGUOUS'; Emit $result; exit 5 }
    $rb = $rows[0].Current.BoundingRectangle
    $result.row = @{ x = [int]($rb.Left + $rb.Width / 2); y = [int]($rb.Top + $rb.Height / 2) }
    if ($Message -and -not $NoSend) {
      if (-not (Click ([int]$result.row.x) ([int]$result.row.y))) { $result.ok = $false; $result.error = 'CLICK_BLOCKED'; Emit $result; exit 7 }
      Start-Sleep -Milliseconds 400
      $tb = $w.FindFirst($tree, (New-Object Windows.Automation.PropertyCondition($ae::ClassNameProperty, 'mmui::ChatTitleBarMasterView')))
      if (-not ($tb -and @($tb.FindAll($tree, (New-Object Windows.Automation.PropertyCondition($ae::NameProperty, $Name)))).Count -ge 1)) { $result.ok = $false; $result.error = 'TITLE_MISMATCH'; $result.sent = $false; Emit $result; exit 9 }
      $box = $w.FindFirst($tree, (New-Object Windows.Automation.AndCondition($editCond, (New-Object Windows.Automation.PropertyCondition($ae::ClassNameProperty, 'mmui::ChatInputField')))))
      if ($box) { $ib = $box.Current.BoundingRectangle; $ix = [int]($ib.Left + $ib.Width / 2); $iy = [int]($ib.Top + $ib.Height / 2) } else { $ix = [int]($wxL + 831); $iy = [int]($wxT + 736) }
      if (-not (Click $ix $iy)) { $result.ok = $false; $result.error = 'CLICK_BLOCKED'; Emit $result; exit 7 }
      Set-Clipboard -Value $Message
      Ctrl 0x41
      [WX.Nat]::keybd_event(0x2E, 0, 0, 0); [WX.Nat]::keybd_event(0x2E, 0, 2, 0)
      Start-Sleep -Milliseconds 60
      Ctrl 0x56
      Start-Sleep -Milliseconds 120
      [WX.Nat]::keybd_event(0x0D, 0, 0, 0); [WX.Nat]::keybd_event(0x0D, 0, 2, 0)
      $result.sent_at = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
      Start-Sleep -Milliseconds 700
      $cell = @($w.FindAll($tree, (New-Object Windows.Automation.PropertyCondition($ae::ClassNameProperty, 'mmui::ChatSessionCell')))) | Where-Object { $_.Current.Name -like ($Name + '*') } | Select-Object -First 1
      $preview = if ($cell) { $cell.Current.Name } else { '' }
      $result.sent = ($preview -like ('*' + $Message + '*'))
      $result.preview_b64 = (B64 $preview)
    }
  }

  $sw.Stop(); $result.elapsedMs = $sw.ElapsedMilliseconds
  Emit $result
  if ($result.sent -eq $false) { exit 10 }
}
catch {
  Emit @{ ok = $false; error = 'EXCEPTION'; detail = $_.Exception.Message; line = $_.InvocationInfo.ScriptLineNumber; elapsedMs = $sw.ElapsedMilliseconds }
  exit 1
}
