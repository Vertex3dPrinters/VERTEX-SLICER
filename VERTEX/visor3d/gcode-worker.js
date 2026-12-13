import {parseGcode} from './gcode_parser.js';
self.onmessage=event=>{try{const result=parseGcode(event.data);const transfers=Object.values(result.groups).flatMap(g=>[g.values.buffer,g.ends.buffer]);self.postMessage({result},transfers);}catch(error){self.postMessage({error:error.message});}};
