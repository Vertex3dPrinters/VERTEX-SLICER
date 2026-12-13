import * as THREE from 'three';

export function addBedSurface(bed, alignment, texture) {
  const [x,y]=alignment.bed_origin_cad;
  const surface=new THREE.Mesh(new THREE.PlaneGeometry(300,300),new THREE.MeshStandardMaterial({
    map:texture,transparent:true,depthWrite:false,roughness:.8,metalness:.05,
    polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2
  }));
  surface.name='Vertex XL sheet SVG';
  // SVG bottom corresponds to the front of the bed, beside the LCD.
  surface.position.set(x+150,y+150,alignment.bed_top_z+.01);
  // The SVG is transparent; cover coincident CAD calibration pads with opaque steel.
  const steel=new THREE.Mesh(surface.geometry,new THREE.MeshStandardMaterial({
    color:0x252727,roughness:.8,metalness:.05,
    polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1
  }));
  steel.name='Opaque steel sheet surface';steel.position.z=-.005;
  surface.add(steel);
  bed.add(surface);
  return surface;
}
