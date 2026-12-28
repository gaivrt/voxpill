/* Run node scripts/prepare-web.cjs. Optional JSON argument is a saved releases/latest response. */
const fs = require('node:fs')
const crypto = require('node:crypto')
const {execFileSync} = require('node:child_process')
process.chdir(require('node:path').join(__dirname, '..'))

const repo = 'gaivrt/voxpill'
const release = JSON.parse(process.argv[2] ? fs.readFileSync(process.argv[2],'utf8') :
  execFileSync('gh',['api','repos/'+repo+'/releases/latest'],{encoding:'utf8'}))
const tag = release.tag_name
if (!/^v\d+\.\d+\.\d+$/.test(tag) || release.draft || release.prerelease !== false) {
  throw Error('Expected a published stable VoxPill release')
}
const base = 'https://github.com/'+repo+'/releases/download/'+tag+'/'
const downloadBase = 'https://gaivrt.com/voxpill/download/'
const assets = new Map()
for (const suffix of ['setup.exe','portable.zip','darwin-arm64.zip','darwin-x86_64.zip','linux-x86_64.tar.gz']) {
  const name = 'VoxPill-'+tag.slice(1)+'-'+suffix
  const asset = release.assets.find(a=>a.name===name && a.state==='uploaded' && a.size>0)
  if (!asset) throw Error('Missing release asset: '+name)
  assets.set(suffix,asset)
}
const pages = ['website/index.html','website/en/index.html'].map(path=>{
  const found = new Set()
  const html = fs.readFileSync(path,'utf8')
    .replace(/https:\/\/gaivrt\.com\/voxpill\/download\/VoxPill-[\d.]+-([^"]+)/g, (_, suffix)=>{
      found.add(suffix)
      return downloadBase + assets.get(suffix).name
    })
    .replace(/<p>v[\d.]+ · /,'<p>'+tag+' · ')
    .replace(/\d+ MB/,Math.round(assets.get('setup.exe').size/1048576)+' MB')
  if (found.size !== assets.size || !html.includes('<p>'+tag+' · ') ||
      !html.includes('class="primary" href="'+downloadBase+assets.get('setup.exe').name+'"')) {
    throw Error('Incomplete download links in '+path)
  }
  return {path,html}
})

const dest = 'website/runtime/'
fs.mkdirSync(dest, {recursive:true})
fs.mkdirSync('build/wasm', {recursive:true})
const archive = 'build/runtime.tar.bz2'
const name = 'sherpa-onnx-wasm-2.0.4-vad-asr-whisper-tiny-en-ten-vad'
if (!fs.existsSync(archive)) {
  execFileSync('curl', ['-fL', 'https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.4/'+name+'.tar.bz2','-o',archive])
}
const hash = data => crypto.createHash('sha256').update(data).digest('hex')
if (hash(fs.readFileSync(archive)) !== '9c5ef4bf7b940b07bf4ee0bff032e1df584ee65ec9f9b6a59f47fdaf97ad7d5e') throw Error('Unexpected WASM archive')
execFileSync('tar',['-xf',archive,'-C','build/wasm','--strip-components','2'])
const main = 'sherpa-onnx-wasm-main-vad-asr'
for (const file of [main+'.wasm','sherpa-onnx-asr.js']) fs.copyFileSync('build/wasm/'+file,dest+file)
// Remove the bundled Whisper and VAD data loader. Populate MEMFS with X-ASR instead.
const js = fs.readFileSync('build/wasm/'+main+'.js','utf8')
const start = js.indexOf('if(!Module["expectedDataFileDownloads"])')
const end = js.indexOf('var arguments_=[];')
if (start<0 || end<start) throw Error('Unexpected Emscripten loader')
fs.writeFileSync(dest+'loader.js',js.slice(0,start)+js.slice(end))
const portable = assets.get('portable.zip')
const zipPath = 'build/'+portable.name
if (!fs.existsSync(zipPath)) {
  execFileSync('curl',['-fL','--retry','3',base+portable.name,'-o',zipPath+'.part'])
  fs.renameSync(zipPath+'.part',zipPath)
}
const zip = fs.readFileSync(zipPath)
if ('sha256:'+hash(zip) !== portable.digest) throw Error('Portable release digest mismatch')
// Read the verified release ZIP's central directory. Keep only the compressed model range.
const files = []
const streams = []
let offset = 0
for (let i=zip.readUInt32LE(zip.length-6); zip.readUInt32LE(i)===0x02014b50;) {
  const len = zip.readUInt16LE(i+28)
  const path = zip.toString('utf8', i+46, i+46+len)
  if (path.startsWith('models/asr/') && !path.endsWith('/')) {
    const local = zip.readUInt32LE(i+42)
    const start = local+30+zip.readUInt16LE(local+26)+zip.readUInt16LE(local+28)
    const end = start+zip.readUInt32LE(i+20)
    const key = path.split('/').pop().split('-')[0]
    if (zip.readUInt16LE(i+10)!==8 || end>zip.length || start>=end) throw Error('Unsupported model entry: '+path)
    streams.push(zip.subarray(start,end))
    files.push({name:key,start:offset,end:offset+end-start})
    offset += end-start
  }
  i += 46+len+zip.readUInt16LE(i+30)+zip.readUInt16LE(i+32)
}
if (files.map(f=>f.name).sort().join()!=='decoder,encoder,joiner,tokens.txt') throw Error('Missing models')
const models = Buffer.concat(streams)
const chunkSize = 16_000_000
const parts = []
for (let start=0; start<models.length; start+=chunkSize) {
  const data = models.subarray(start,start+chunkSize)
  const id = hash(data)
  fs.writeFileSync(dest+id,data)
  parts.push({id,size:data.length})
}
fs.writeFileSync(dest+'manifest.json',JSON.stringify({files,parts}))

for (const {path,html} of pages) fs.writeFileSync(path,html)
console.log('Built Chinese and English pages and trial model for '+tag)
