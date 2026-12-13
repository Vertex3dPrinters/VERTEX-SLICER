// Windows icon resource builder. Original VERTEX artwork on a white circular badge.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const ref=path.resolve(__dirname,'../reference'),icons=path.resolve(process.argv[2],'resources/icons');
const png=fs.readFileSync(path.join(ref,'vertex-triangle-256.png'));
const chunks=[];
for(let i=8;i<png.length;){const n=png.readUInt32BE(i);if(png.toString('ascii',i+4,i+8)==='IDAT')chunks.push(png.subarray(i+8,i+8+n));i+=12+n;}
const raw=z.inflateSync(Buffer.concat(chunks));
if(raw.length!==256*1025||Array.from({length:256},(_,i)=>raw[i*1025]).some(Boolean))throw Error('Use original unfiltered RGBA reference');
function chunk(type,data) {
 const b=Buffer.alloc(data.length+12);b.writeUInt32BE(data.length);b.write(type,4);data.copy(b,8);
 let crc=-1;for(const byte of b.subarray(4,-4)){crc^=byte;for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
 b.writeUInt32BE((~crc)>>>0,b.length-4);return b;
}
function badge(size) {
 const ihdr=Buffer.from(png.subarray(16,29));ihdr.writeUInt32BE(size);ihdr.writeUInt32BE(size,4);
 const data=Buffer.alloc(size*(4*size+1));
 for(let y=0;y<size;y++)for(let x=0;x<size;x++){
  let a=0,ink=0;
  for(let dy=0;dy<8;dy++)for(let dx=0;dx<8;dx++){
   const u=(x+(dx+.5)/8)/size-.5,v=(y+(dy+.5)/8)/size-.5;
   if(u*u+v*v>.25)continue;
   a++;
   const sx=Math.floor((u/.88+.5)*256),sy=Math.floor(((v+.045)/.88+.5)*256);
   if(sx<0||sx>=256||sy<0||sy>=256)continue;
   const o=1025*sy+4*sx+1;
   ink+=raw[o+3]*(255-raw[o])/255;
  }
  const pos=y*(size*4+1)+4*x+1;
  data.fill(a?Math.round(255-ink/a):0,pos,pos+3);data[pos+3]=Math.round(255*a/64);
 }
 if(data[4]!==0||data[(size/2)*(size*4+1)+4*(size/2)+1]>32)throw Error('icon geometry');
 return Buffer.concat([png.subarray(0,8),chunk('IHDR',ihdr),chunk('IDAT',z.deflateSync(data)),chunk('IEND',Buffer.alloc(0))])
}
const sizes=[16,20,24,30,32,40,48,64,96,128,192,256],header=Buffer.alloc(6+sizes.length*16),images=new Map();
header.writeUInt16LE(1,2);header.writeUInt16LE(sizes.length,4);
let offset=header.length;
sizes.forEach((s,j)=>{const bytes=badge(s),i=6+j*16;images.set(s,bytes);header[i]=header[i+1]=s%256;header.writeUInt16LE(1,i+4);header.writeUInt16LE(32,i+6);header.writeUInt32LE(bytes.length,i+8);header.writeUInt32LE(offset,i+12);offset+=bytes.length;});
const ico=Buffer.concat([header,...images.values()]);
fs.writeFileSync(path.join(ref,'vertex-round.ico'),ico);
for(const n of fs.readdirSync(icons)){
 if(!n.startsWith('PrusaSlicer'))continue;
 if(n.endsWith('.ico'))fs.writeFileSync(path.join(icons,n),ico);
 if(n.endsWith('.png')&&!process.argv.includes('--windows-only'))fs.writeFileSync(path.join(icons,n),images.get(Number(n.match(/_(\d+)px/)?.[1]||256)));
}
console.log('PASS Windows ICO',sizes,ico.length);