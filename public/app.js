const urlInput = document.getElementById('urlInput')
const resolveBtn = document.getElementById('resolveBtn')
const errorEl = document.getElementById('error')
const resultEl = document.getElementById('result')
const titleEl = document.getElementById('title')
const platformEl = document.getElementById('platform')
const formatsEl = document.getElementById('formats')
const thumbEl = document.getElementById('thumb')
const downloadVideoBtn = document.getElementById('downloadVideo')
const downloadAudioBtn = document.getElementById('downloadAudio')

let currentDirectUrl = ''
let currentMediaUrl = ''
let currentPlatform = ''
let currentTitle = ''

function showError(msg) {
  errorEl.textContent = msg
  errorEl.classList.remove('hidden')
  resultEl.classList.add('hidden')
}

function hideError() {
  errorEl.classList.add('hidden')
}

async function resolveLink() {
  const url = urlInput.value.trim()
  if (!url) {
    showError('Please paste a link')
    return
  }

  hideError()
  resultEl.classList.add('hidden')
  resolveBtn.disabled = true
  resolveBtn.textContent = 'Extracting...'

  currentMediaUrl = url

  try {
    const res = await fetch('/api/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    })

    if (!res.ok) {
      const errText = await res.text()
      throw new Error(errText || 'Failed to extract video')
    }

    const data = await res.json()
    currentDirectUrl = data.direct_url || ''
    currentPlatform = data.platform || 'unknown'
    currentTitle = data.title || 'Video'

    titleEl.textContent = currentTitle
    platformEl.textContent = currentPlatform.toUpperCase()

    // Show formats
    formatsEl.innerHTML = ''
    ;(data.formats || []).forEach((f) => {
      const chip = document.createElement('span')
      chip.className = 'format-chip'
      let label = f.ext || 'file'
      if (f.quality) label += ' · ' + f.quality
      chip.textContent = label
      formatsEl.appendChild(chip)
    })

    // Show thumbnail
    if (data.thumbnail) {
      thumbEl.src = data.thumbnail
      thumbEl.style.display = 'block'
    } else {
      thumbEl.style.display = 'none'
    }

    // If no direct URL (no extractor configured), warn user
    if (!currentDirectUrl) {
      showWarning('Direct video URL not available. Configure EXTRACTOR_URL for full download support.')
    }

    resultEl.classList.remove('hidden')
  } catch (err) {
    showError(err.message || 'Could not extract this link. Make sure it is a public video link.')
  } finally {
    resolveBtn.disabled = false
    resolveBtn.textContent = 'Extract Video'
  }
}

function showWarning(msg) {
  const existing = document.getElementById('warning')
  if (existing) existing.remove()
  const div = document.createElement('div')
  div.id = 'warning'
  div.className = 'error'
  div.style.background = 'rgba(255, 193, 7, 0.1)'
  div.style.borderColor = 'rgba(255, 193, 7, 0.3)'
  div.style.color = '#ffa000'
  div.textContent = msg
  resultEl.insertBefore(div, resultEl.firstChild)
}

function downloadMedia() {
  const ref = window.location.origin

  if (currentDirectUrl) {
    // Direct video URL from extractor service
    window.open(currentDirectUrl, '_blank')
  } else {
    // Fallback: proxy the original page URL
    const proxyUrl = '/api/media?url=' + encodeURIComponent(currentMediaUrl) + '&ref=' + encodeURIComponent(ref)
    window.open(proxyUrl, '_blank')
  }
}

resolveBtn.addEventListener('click', resolveLink)

urlInput.addEventListener('keypress', (e) => {
  if (e.key === 'Enter') resolveLink()
})

downloadVideoBtn.addEventListener('click', downloadMedia)
downloadAudioBtn.addEventListener('click', downloadMedia)
