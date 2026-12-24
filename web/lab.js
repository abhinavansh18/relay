const el = id => document.getElementById(id)
const canvas = document.querySelector('canvas'), ctx = canvas.getContext('2d')
const size = 131072, total = 128
let index, online, cache, history, bytes, epoch = 0
function log(message) {
  const line = document.createElement('div')
  line.textContent = new Date().toTimeString().slice(0,8) + '  ' + message
  el('log').prepend(line)
  if (el('log').children.length > 4) el('log').lastChild.remove()
}
function render() {
  document.body.classList.toggle('off', !online)
  el('state').textContent = index === total ? 'Verified' : online ? 'Sending' : 'Interrupted'
  el('peer').textContent = online ? 'Online' : 'Offline'
  el('toggle').textContent = online ? 'Disconnect receiver' : 'Reconnect receiver'
  el('percent').textContent = Math.floor(index / total * 100) + '%'
  el('progress').textContent = index + ' / 128 blocks'
}
function restart() {
  epoch++
  online = true
  index = bytes = 0
  cache = new Map()
  history = Array(60).fill(0)
  el('blocks').replaceChildren(...Array.from({length:total}, () => document.createElement('div')))
  el('log').replaceChildren()
  log('Started 16 MiB sample')
  render()
  tick(epoch)
}
async function hash(data) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data))).join('-')
}
async function tick(run) {
  if (run !== epoch || index === total) return
  if (online) {
    const data = new Uint8Array(size).fill(index % 5 ? index : 0)
    const key = await hash(data)
    const reused = cache.has(key)
    const copy = cache.get(key) || data.slice()
    const verified = await hash(copy)
    if (run !== epoch) return
    if (verified !== key) return log('Integrity failure')
    if (online) {
      if (!reused) bytes += size
      cache.set(key,copy)
      el('blocks').children[index++].className = reused ? 'reuse' : 'ok'
      if (index === total) log('All blocks verified')
      render()
    }
  }
  setTimeout(() => tick(run), 120 + Math.random()*260)
}
el('toggle').onclick = () => {
  online = !online
  log((online ? 'Connected at ' : 'Offline at ') + index + ' blocks')
  render()
}
el('reset').onclick = restart
restart()
let last = performance.now()
setInterval(() => {
  const now = performance.now(), rate = bytes * 1000 / (now-last) / 1048576
  last = now
  bytes = 0
  history.push(rate)
  history.shift()
  el('rate').textContent = rate.toFixed(2) + ' MiB/s'
  ctx.clearRect(0,0,760,150)
  ctx.beginPath()
  history.forEach((v,i) => ctx.lineTo(i*760/59,147-Math.min(143,v*128)))
  ctx.lineWidth = 3
  ctx.strokeStyle = '#a7f5c6'
  ctx.stroke()
  ctx.lineTo(760,150)
  ctx.lineTo(0,150)
  ctx.fillStyle = '#a7f5c620'
  ctx.fill()
},500)
