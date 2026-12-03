const escapeIcs = (value:string) => value.replace(/\\/g,'\\\\').replace(/\r?\n/g,'\\n').replace(/([,;])/g,'\\$1')
function fold(line:string) {
  const encoder=new TextEncoder()
  let result='', bytes=0
  for(const char of line) {
    const size=encoder.encode(char).length
    if(bytes+size>75) { result+='\r\n '; bytes=1 }
    result+=char
    bytes+=size
  }
  return result
}
export function makeIcs(id:string,title:string,day:string,url:string,stamp=new Date()) {
  const next=new Date(Date.parse(day+'T12:00:00Z')+86400000).toISOString().slice(0,10)
  return ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//ACCESS//Calendar UK//UK','CALSCALE:GREGORIAN','BEGIN:VEVENT',
    'UID:'+escapeIcs(id)+'@access-education','DTSTAMP:'+stamp.toISOString().replace(/[-:]|\.\d{3}/g,''),
    'DTSTART;VALUE=DATE:'+day.replaceAll('-',''),'DTEND;VALUE=DATE:'+next.replaceAll('-',''),
    'SUMMARY:'+escapeIcs(title),'URL:'+url,'END:VEVENT','END:VCALENDAR',''].map(fold).join('\r\n')
}
export function download(name:string, content:string, type:string) {
  const url=URL.createObjectURL(new Blob([content],{type}))
  const a=document.createElement('a')
  a.href=url; a.download=name; a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}