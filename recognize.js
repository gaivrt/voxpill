let recognizer
var Module = {onRuntimeInitialized: () => init().catch(fail), onAbort:fail}

function fail(error) {
  console.error(error)
  postMessage({error:true})
}

async function digest(blob) {
  const bytes = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,'0')).join('')
}

async function init() {
  const {files,parts,first=0} = await (await fetch('runtime/manifest.json',{cache:'no-cache'})).json()
  let cache
  try { cache = await caches.open('voxpill-models') } catch {}
  const blobs = []
  const total = parts.reduce((sum,p) => sum+p.size,0)
  let done = 0, last = -1
  for (const {id,size} of parts) {
    const url = new URL('runtime/'+id, location.href).href
    const cached = await cache?.match(url).catch(()=>null)
    const response = cached || await fetch(url)
    if (!response.ok) throw Error('Missing package data')
    const reader = response.body.getReader()
    const chunks = []
    while (true) {
      const result = await reader.read()
      if (result.done) break
      chunks.push(result.value)
      done += result.value.length
      const progress = Math.min(99,Math.floor(done/total*100))
      if (progress !== last) postMessage({progress})
      last = progress
    }
    const blob = new Blob(chunks)
    if (blob.size !== size || await digest(blob) !== id) {
      await cache?.delete(url)
      throw Error('Invalid package data')
    }
    blobs.push(blob)
    if (!cached) await cache?.put(url,new Response(blob)).catch(()=>{})
  }
  const models = new Blob(blobs)
  for (const {name,start,end} of files) {
    const compressed = models.slice(start-first,end-first)
    const stream = compressed.stream().pipeThrough(new DecompressionStream('deflate-raw'))
    const data = new Uint8Array(await new Response(stream).arrayBuffer())
    Module.FS_createDataFile('/', name, data, true, false, true)
  }
  recognizer = new OfflineRecognizer({
    modelConfig: {
      tokens:'./tokens.txt', modelType:'transducer',
      transducer:{encoder:'./encoder',decoder:'./decoder',joiner:'./joiner'}
    }
  }, Module)
  postMessage({ready:true})
}

onmessage = ({data}) => {
  try {
    const stream = recognizer.createStream()
    try {
      stream.acceptWaveform(16000,data.audio)
      recognizer.decode(stream)
      postMessage({text:recognizer.getResult(stream).text.trim(),final:data.final})
    } finally { stream.free() }
  } catch(error) { fail(error) }
}
Module.locateFile = file => 'runtime/'+file
importScripts('runtime/sherpa-onnx-asr.js','runtime/loader.js')
