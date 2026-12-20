$map=[IO.MemoryMappedFiles.MemoryMappedFile]::OpenExisting('Local\FRCS.v2',[IO.MemoryMappedFiles.MemoryMappedFileRights]::Read)
$v=$map.CreateViewAccessor(0,0,[IO.MemoryMappedFiles.MemoryMappedFileAccess]::Read)
try {
  for($attempt=0;$attempt -lt 100;$attempt++){
    Start-Sleep -Milliseconds 25
    $frame=$v.ReadInt32(4)
    if($frame -le 0){continue}
    $t=$v.ReadInt64(8)
    $length=$v.ReadInt32(16)
    if($length -le 0 -or $length -gt 1048512){continue}
    $jpeg=New-Object byte[] $length
    $null=$v.ReadArray(64,$jpeg,0,$length)
    if($v.ReadInt32(4) -ne $frame){continue}
    $last=$v.ReadInt32(0)
    for($i=$last;$i -gt [Math]::Max(0,$last-128);$i--){
      $o=1048576+(($i-1)%128)*65568
      if($v.ReadInt32($o) -ne $i){continue}
      $start=$v.ReadInt64($o+8)
      $n=$v.ReadInt32($o+16)
      if($n -lt 4 -or $n -gt 65536 -or ($v.ReadInt32($o+20) -band 4)){continue}
      if($start -le $t -and $t -lt ($start+$n*10000000.0/192000)){
        $pcm=New-Object byte[] $n
        $null=$v.ReadArray($o+32,$pcm,0,$n)
        if($v.ReadInt32($o) -ne $i){continue}
        return [pscustomobject]@{Frame=$frame;Packet=$i;VideoTicks=$t;AudioTicks=$start;OffsetMs=($t-$start)/10000;JPEG=$jpeg;PCM=$pcm}
      }
    }
  }
  throw 'No overlapping timestamps'
} finally {$v.Dispose();$map.Dispose()}
