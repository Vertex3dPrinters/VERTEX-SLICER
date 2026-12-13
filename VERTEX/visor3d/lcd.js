import {t, viewerLocale, localeCode} from './locale.js';
const canvas = document.getElementById('lcd-screen');
const status = document.getElementById('lcd-status');
const placeholder = document.getElementById('lcd-placeholder');
const context = canvas.getContext('2d');
let font = null, lastFrame = '';
// Status and the two centred rows of the 20x4 panel. The same canvas drives the 3D LCD.
const prompts = {
  es:['Desconectado','Conecta el','cable USB'],
  en:['Disconnected','Connect the','USB cable'],
  de:['Getrennt','USB-Kabel','anschließen'],
  fr:['Déconnecté','Branchez le','câble USB'],
  it:['Disconnessa','Collega il','cavo USB'],
  pt:['Desconectada','Conecte o','cabo USB'],
  ca:['Desconnectada','Connecta el','cable USB'],
  cs:['Odpojeno','Připojte','kabel USB'],
  pl:['Rozłączono','Podłącz','kabel USB'],
  nl:['Niet verbonden','Sluit de','USB-kabel aan'],
  fi:['Ei yhteyttä','Liitä','USB-kaapeli'],
  hu:['Nincs kapcsolat','Csatlakoztassa','az USB-kábelt'],
  sl:['Ni povezave','Priklopite','kabel USB'],
  tr:['Bağlantı yok','USB kablosunu','bağlayın'],
  ru:['Отключено','Подключите','кабель USB'],
  be:['Адключана','Падключыце','кабель USB'],
  uk:['Відключено','Підключіть','кабель USB'],
  ja:['未接続','USBケーブルを','接続してください'],
  ko:['연결 끊김','USB 케이블을','연결하세요'],
  zh:['未连接','请连接','USB 数据线'],
  tw:['未連線','請連接','USB 傳輸線']
};
let language;
let offline;
export function offlineStatus(state) {
  const locale = viewerLocale(state.viewer_language || language).toLowerCase().replaceAll('_','-');
  const code = localeCode(locale);
  const [label,one,two] = prompts[code] || prompts.en;
  if (language !== locale) {
    language = locale;
    const rows = ['',one,two,''].map(row => (' '.repeat(Math.floor((20-row.length)/2))+row).padEnd(20));
    offline = {signature:'usb-disconnected-'+locale,control:4,cursor:255,rows,
      cells:Array.from(rows.join(''),char=>char.charCodeAt(0)),glyphs:Array(64).fill(0)};
  }
  return label;
}

// The physical LCD font lacks some alphabets. Rasterize those prompts onto a dot grid.
function unicodeRows(rows) {
  const bitmap=document.createElement('canvas');
  bitmap.width=180;bitmap.height=54;
  const ctx=bitmap.getContext('2d');
  ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='bold 13px sans-serif';
  rows.forEach((row,index)=>ctx.fillText(row.trim(),90,7+index*13.5,174));
  const pixels=ctx.getImageData(0,0,180,54).data;
  for(let y=0;y<54;y++) for(let x=0;x<180;x++) {
    context.fillStyle=pixels[(y*180+x)*4+3]>95?'#f4faff':'#10164c';
    context.fillRect(12+x*2,12+y*2,1.7,1.7);
  }
}

export function usbConnected(state) {
  return state.usb_connected ?? !!(state.connected || (state.lcd_at && Date.now()/1000-state.lcd_at<6));
}
fetch('/assets/lcd-font.json').then(r => {
  if (!r.ok) throw new Error('LCD font unavailable');
  return r.json();
}).then(data => {
  if (data.glyphs.length !== 1792) throw new Error('Invalid LCD font');
  font = data.glyphs;
}).catch(() => {placeholder.textContent = t('No se ha podido cargar la tipografía de la LCD.');});

export function renderLcd(state) {
  const connected = usbConnected(state);
  const disconnected = offlineStatus(state);
  const lcd = connected ? state.lcd : offline;
  status.classList.toggle('error', !connected);
  if (!lcd || !font) {
    canvas.hidden = true;
    placeholder.hidden = false;
    status.textContent = connected ? t('Esperando') : disconnected;status.classList.remove('live');
    return;
  }
  canvas.hidden = false;
  placeholder.hidden = true;
  const age = Math.max(0, Date.now()/1000 - state.lcd_at);
  status.textContent = !connected ? disconnected : age < 6 ? t('En vivo') : t('Sin señal');
  status.classList.toggle('live',connected && age<6);
  canvas.classList.toggle('stale', connected && age >= 6);
  const blink = (lcd.control & 1) && Math.floor(Date.now()/500) % 2;
  const key = `${lcd.signature}|${blink}`;
  if (key === lastFrame) return;
  lastFrame = key;
  canvas.setAttribute('aria-label', (lcd.control & 4) ? t('Pantalla de la impresora:')+'\n'+lcd.rows.join('\n') : t('Pantalla de la impresora apagada'));
  context.fillStyle = '#0b1048';
  context.fillRect(0, 0, canvas.width, canvas.height);
  if(!connected && lcd.cells.some(code=>code>126)) {
    unicodeRows(lcd.rows);
    return true;
  }
  const cursor = lcd.cursor;
  const cursorIndex = cursor < 20 ? cursor : cursor < 40 ? cursor+20 :
    cursor >= 64 && cursor < 84 ? cursor-44 : cursor >= 84 && cursor < 104 ? cursor-24 : -1;
  for (let cell = 0; cell < 80; cell++) {
    const code = lcd.cells[cell], x = 12+(cell%20)*18, y = 12+Math.floor(cell/20)*27;
    for (let row = 0; row < 8; row++) {
      let bits = code < 16 ? lcd.glyphs[(code & 7)*8+row] : row < 7 ? font[code*7+row] : 0;
      if (cell === cursorIndex && (blink || ((lcd.control & 2) && row === 7))) bits = 31;
      for (let col = 0; col < 5; col++) {
        context.fillStyle = (lcd.control & 4) && (bits & (16 >> col)) ? '#f4faff' : '#10164c';
        context.fillRect(x+col*3, y+row*3, 2.4, 2.4);
      }
    }
  }
  return true;
}
