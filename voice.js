const t = (zh, en) => document.documentElement.lang === 'en' ? en : zh
const button = document.querySelector('#try')
const label = button.querySelector('span')
const demo = document.querySelector('#demo')
const statusLine = demo.querySelector('p')
const output = document.querySelector('output')
const copy = document.querySelector('#copy')
const workerUrl = new URL('recognize.js', document.currentScript.src)
let worker

const progress = demo.querySelector('progress')

function show(text, message, action, busy = false) {
  demo.hidden = false
  label.textContent = text
  statusLine.textContent = message
  button.disabled = !action
  button.onclick = action
  button.classList.toggle('busy', busy)
}

function loadFailed() {
  if (session) finish("", "")
  enabled = false
  button.classList.remove("armed")
  progress.hidden = true
  worker?.terminate()
  worker = null
  show(t('重新加载','Retry'), t('无法加载模型，请检查网络或改用桌面浏览器。','Could not load the model. Check your connection or try a desktop browser.'), load)
}

function load() {
  progress.hidden = false
  progress.removeAttribute("value")
  show(t('正在加载','Loading'), '', null, true)
  try {
    worker = new Worker(workerUrl)
    worker.onerror = loadFailed
    worker.onmessage = ({data}) => {
      if (data.error) return loadFailed()
      if (data.progress !== undefined) {
        progress.value = data.progress
      } else if (data.ready) {
        progress.hidden = true
        ready(t('也可以按住右 Ctrl 说话，最长 20 秒。','Or hold Right Ctrl to talk for up to 20 seconds.'))
      } else transcript(data)
    }
  } catch { loadFailed() }
}
const capsule = document.querySelector('.capsule')
const subtitle = capsule.querySelector('span')
const bars = capsule.querySelectorAll('b')
const stage = document.querySelector('.stage')
const measure = document.createElement('canvas').getContext('2d')
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
let session, enabled = false, frame, target = '', level = 0

function ready(message = '') {
  enabled = true
  show(t('按住说话','Hold to talk'), message, null)
  button.disabled = false
  button.classList.add('armed')
  button.setAttribute('aria-pressed','false')
  button.onclick = null
}

function animate(now) {
  const s = session
  if (!s) return
  if (!reduced.matches) {
    const speed = s.released ? .008 : .0052
    bars.forEach((bar,i) => {
      const wave = (1 + Math.sin(now*speed + i*1.35)) / 2
      bar.style.height = (4 + wave*(6 + level*14))+'px'
    })
  }
  let current = subtitle.textContent
  if (current !== target && now >= s.nextChar) {
    while (!target.startsWith(current)) current = current.slice(0,-1)
    subtitle.textContent = reduced.matches ? target : target.slice(0,current.length+1)
    s.nextChar = now + Math.min(45,230/(target.length-current.length))
    if (s.width >= stage.clientWidth) subtitle.scrollLeft = subtitle.scrollWidth
  }
  frame = requestAnimationFrame(animate)
}

function decode(s, final) {
  const audio = s.samples.slice(0,s.length)
  s.pending = true
  s.next = s.length + 7680
  worker.postMessage({audio,final},[audio.buffer])
}

function releaseAudio(s) {
  clearTimeout(s.timer)
  s.node?.disconnect()
  s.stream?.getTracks().forEach(track => track.stop())
  if (s.context && s.context.state !== 'closed') s.context.close()
}

function finish(text, message) {
  if (session) releaseAudio(session)
  session = null
  cancelAnimationFrame(frame)
  capsule.hidden = true
  output.textContent = text
  output.hidden = copy.hidden = !text
  stage.classList.toggle('occupied',!!text)
  copy.textContent = t('复制文字','Copy text')
  ready(message)
}

function transcript(data) {
  if (!session) return
  data.text = data.text.replace(/([，。！？]) +(?=[\u3400-\u9fff])/g,'$1')
  if (data.final) {
    finish(data.text, data.text ? '' : t('没有听清，请再试一次。','No speech detected. Try again.'))
  } else if (!session.released) {
    session.pending = false
    target = data.text
    measure.font = getComputedStyle(subtitle).font
    session.width = Math.max(session.width, 82 + Math.ceil(measure.measureText(target).width))
    capsule.style.width = Math.min(stage.clientWidth,session.width)+'px'
  }
}

async function startHold(source) {
  if (!enabled || session) return
  const s = session = {source,width:64,length:0,samples:new Float32Array(320000),next:9600,nextChar:0}
  target = subtitle.textContent = ''
  level = 0
  capsule.style.width = '64px'
  stage.classList.add('occupied')
  output.hidden = copy.hidden = true
  capsule.hidden = false
  button.setAttribute('aria-pressed','true')
  label.textContent = t('松开结束','Release')
  statusLine.textContent = t('请允许使用麦克风。','Allow microphone access.')
  frame = requestAnimationFrame(animate)
  try {
    const context = s.context = new AudioContext({sampleRate:16000})
    await context.resume()
    if (session !== s) return
    const stream = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1}})
    if (session !== s) {
      stream.getTracks().forEach(track => track.stop())
      return
    }
    s.stream = stream
    await context.audioWorklet.addModule(new URL('capture.js',workerUrl))
    if (session !== s) return
    const node = s.node = new AudioWorkletNode(context,'capture')
    node.port.onmessage = ({data}) => {
      if (session !== s || s.released) return
      s.samples.set(data,s.length)
      s.length += data.length
      const rms = Math.sqrt(data.reduce((sum,x)=>sum+x*x,0)/data.length)
      level = Math.max(level*.72, Math.min(1,rms*14))
      if (s.length >= s.samples.length) stopHold()
      else if (!s.pending && s.length >= s.next) decode(s,false)
    }
    context.createMediaStreamSource(stream).connect(node).connect(context.destination)
    statusLine.textContent = ''
    s.timer = setTimeout(()=>{if (session===s) stopHold()},20000)
    stream.getAudioTracks()[0].onended = () => { if (session===s) stopHold() }
  } catch {
    if (session === s) finish('',t('请检查麦克风权限，或使用新版浏览器。','Check microphone permissions or try a recent browser.'))
  }
}

function stopHold(source) {
  const s = session
  if (!s || s.released || (source && s.source !== source)) return
  s.released = true
  releaseAudio(s)
  if (s.length < 3200) return finish('',t('按住按钮或右 Ctrl 说话，松开结束。','Hold the button or Right Ctrl while speaking.'))
  label.textContent = t('识别中','Finishing')
  button.setAttribute('aria-pressed','false')
  level = 0
  decode(s,true)
}

button.addEventListener('pointerdown',e=>{
  if (!enabled || e.button !== 0 || !e.isPrimary) return
  button.setPointerCapture(e.pointerId)
  startHold(e.pointerId)
})
for (const event of ['pointerup','pointercancel','lostpointercapture']) {
  button.addEventListener(event,e=>stopHold(e.pointerId))
}
button.oncontextmenu = e=>{ if (enabled) e.preventDefault() }
window.addEventListener('keydown', e=>{
  if (!enabled || !(e.code==='ControlRight' || (e.target===button && ['Space','Enter'].includes(e.code)))) return
  e.preventDefault()
  if (!e.repeat) startHold(e.code)
})
window.addEventListener('keyup',e=>stopHold(e.code))
window.addEventListener('blur',()=>stopHold())
window.addEventListener('pagehide',()=>stopHold())
document.addEventListener('visibilitychange',()=>{if(document.hidden) stopHold()})
copy.onclick = async () => {
  try {
    await navigator.clipboard.writeText(output.textContent)
    copy.textContent = t('已复制','Copied')
  } catch {
    copy.textContent = t('请选中文字手动复制','Select the text to copy manually')
  }
}
button.hidden = false
button.onclick = () => {
  if (location.protocol === 'file:' || !navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
    demo.hidden = false
    statusLine.textContent = t('请用支持录音的浏览器通过 HTTPS 或本机预览地址打开。','Use HTTPS or localhost in a browser with microphone support.')
    return
  }
  load()
}
