export type Pose = { x:number; z:number; yaw:number; pitch:number; low:boolean; torch:boolean }
export type Target = [name:string, x:number, y:number, z:number, radius:number, reach:number]
export type Layout = {
  blocks:[x:number, z:number, width:number, depth:number, height:number][]
  radius:number
  targets:Record<string,Target>
  start:Pose
  poses:Record<string,Pose>
  pages:string[][]
}

export function walkable(x:number, z:number, map:Layout) {
  const r = map.radius
  return z > -4+r && z < 11.5-r && Math.abs(x) < (z>2.8 ? 1.65 : 4.5)-r &&
    map.blocks.every(([bx,bz,w,d]) => Math.abs(x-bx) >= w/2+r || Math.abs(z-bz) >= d/2+r)
}

// 与服务端共用物件中心、半径和遮挡体。准星只在触手可及的范围内响应。
export function aim(p:Pose, map:Layout) {
  const y = p.low ? .69 : 1.61
  let best = Infinity, name = ''
  for (const [key,[,tx,ty,tz,radius,reach]] of Object.entries(map.targets)) {
    const dx=tx-p.x, dy=ty-y, dz=tz-p.z
    const dist=Math.hypot(dx,dy,dz)
    if (dist>reach) continue
    const dot=Math.sin(p.pitch)*dy-Math.cos(p.pitch)*(Math.sin(p.yaw)*dx+Math.cos(p.yaw)*dz)
    const offset=(dist*dist-dot*dot)/(radius*radius)
    if (dot<=0 || offset>1 || offset>=best) continue
    const blocked=map.blocks.some(([bx,bz,w,d,h]) => {
      if (Math.abs(tx-bx)<=w/2+.025 && Math.abs(tz-bz)<=d/2+.025 && ty<=h+.06) return false
      for(let i=1;i<36;i++) {
        const t=i/36
        if (y+dy*t<h && Math.abs(p.x+dx*t-bx)<w/2 && Math.abs(p.z+dz*t-bz)<d/2) return true
      }
      return false
    })
    if (!blocked) { best=offset; name=key }
  }
  return name
}
