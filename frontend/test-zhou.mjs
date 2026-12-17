// Run from the repository root with node frontend/test-zhou.mjs.
import {readFile} from 'node:fs/promises'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'
import {createServer} from 'vite'
import {Group} from 'three'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'

const vite = await createServer({
  root:fileURLToPath(new URL('.',import.meta.url)),configFile:false,
  server:{middlewareMode:true,ws:false,hmr:false,watch:null},optimizeDeps:{noDiscovery:true}
})
const original = GLTFLoader.prototype.loadAsync
try {
  const {zhouActor,zhouHand} = await vite.ssrLoadModule('/src/night/zhou.ts')
  for(const [role,file] of Object.entries({doctor:'fang_jingyi',nurse:'lin_xiujuan',family:'zhou_mingshan',orderly:'zheng_fusheng'})){
  const data=await readFile(new URL('public/night/'+file+'.glb',import.meta.url))
  const model=await new GLTFLoader().parseAsync(Uint8Array.from(data).buffer,'')
  let faces=0
  model.scene.traverse(n=>{if(n.isSkinnedMesh)faces+=n.geometry.index.count/3})
  assert(faces>0&&faces<=(role==='family'?25000:20000))
  if(role==='family'){
    const doc=model.parser.json
    assert.equal(model.animations.length,1)
    assert(model.animations[0].duration>0)
    assert(data.length<=1500000 && doc.materials.length<=8)
    assert(!doc.extensionsRequired?.length&&!doc.buffers.some(b=>b.uri)&&!doc.images?.length)
    assert(doc.materials.some(m=>m.name==='glass'))
    // A misplaced garment seam used to follow the head on crouch.
    model.scene.traverse(mesh=>{
      if(!mesh.isSkinnedMesh)return
      const {position,skinIndex,skinWeight}=mesh.geometry.attributes
      const head=mesh.skeleton.bones.findIndex(b=>b.name==='head')
      for(let i=0;i<position.count;i++){
        if(position.getY(i)>=1.5)continue
        for(let j=0;j<4;j++){
          if(skinIndex.getComponent(i,j)===head)assert.equal(skinWeight.getComponent(i,j),0)
        }
      }
    })
    for(const name of ['body','grip','injury','sleeve'])assert(model.scene.getObjectByName(name))
    for(const name of ['head','spine','pelvis',...['L','R'].flatMap(s=>['hip','shin','foot','arm','fore'].map(k=>k+s))]){
      assert(model.scene.getObjectByName(name)?.isBone)
    }
  }
  const pose={x:0,z:0,yaw:-Math.PI,pitch:0,low:false,torch:false}
  const tick=rig=>rig.tick(pose,1/60,0,0)
  let released=0
  const backup=()=>({root:new Group(),tick(){},dispose(){released++;this.root.removeFromParent()}})
  GLTFLoader.prototype.loadAsync=async()=>model
  const rig=zhouActor(backup(),role)
  await new Promise(setImmediate)
  assert.equal(released,1)
  const part=name=>rig.root.getObjectByName(name)
  tick(rig)
  assert.equal(part('injury').visible,false)
  pose.x=1
  for(let i=0;i<4;i++)tick(rig)
  assert(Math.abs(part('hipL').rotation.x-part('hipR').rotation.x)>.2)
  Object.assign(pose,{pitch:.3,low:true,torch:true})
  for(let i=0;i<80;i++)tick(rig)
  assert(part('pelvis').position.y<.55)
  assert(part('head').rotation.x<-.65)
  assert(part(role==='family'?'foreR':'foreL').rotation.x<-1)
  rig.tick(pose,.1,1,1)
  assert(part('injury').visible)
  rig.tick(pose,.1,2,1)
  assert(part('spine').rotation.z>.1)
  tick(rig)
  assert(!part('injury').visible)
  rig.dispose()
  assert(!model.scene.parent)
  const hand=new Group()
  const grip=zhouHand(hand)
  grip.release()
  await new Promise(setImmediate)
  assert.equal(hand.children.length,0)
  console.log('OK',role,faces,'triangles, walking, crouch, pitch, torch, injuries, recovery, disposal')
  }
} finally {
  GLTFLoader.prototype.loadAsync=original
  await vite.close()
}
