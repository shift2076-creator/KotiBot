(() => {
  'use strict';
  const toggle = document.getElementById('use-bitwarden');
  const details = document.querySelector('.bw-details');
  if (toggle && details) toggle.addEventListener('change', () => { details.hidden = !toggle.checked; });
  const button = document.getElementById('copy-server');
  const server = document.getElementById('vault-server');
  const status = document.getElementById('copy-server-status');
  if (!button || !server || !status) return;
  button.hidden = false;
  button.addEventListener('click', async () => {
    status.textContent = '';
    try {
      await navigator.clipboard.writeText(server.value.trim());
      status.textContent = 'Server address copied.';
    } catch {
      server.focus();
      server.select();
      status.textContent = 'Copy the selected server address.';
    }
  });

  // KotiBot Key registers with the server the first time it starts. When the number of Key phones goes
  // up while this page is open, the download icon becomes a launch icon.
  const key = document.getElementById('key-get');
  if (key) {
    const launchIcon = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="currentColor" d="M8 5v14l11-7z"/></svg>';
    let baseline = null;
    const check = async () => {
      try {
        const answer = await (await fetch('/api/join/key-count', { cache: 'no-store' })).json();
        if (baseline === null) { baseline = answer.keys; return true; }
        if (answer.keys > baseline) {
          key.href = key.dataset.launch;
          key.removeAttribute('download');
          key.setAttribute('aria-label', 'Launch KotiBot Key');
          key.title = 'Launch KotiBot Key';
          key.innerHTML = launchIcon;
          key.classList.add('app-open');
          return false;
        }
      } catch { /* keep the download icon */ }
      return true;
    };
    const poll = async () => { if (await check()) setTimeout(poll, 4000); };
    poll();
  }
})();
