// Keeps each color picker and its text field in step (no inline scripts: the CSP allows only 'self').
document.addEventListener('input', (e) => {
  const t = e.target;
  if (t.type === 'color' && t.dataset.for) document.getElementById(t.dataset.for).value = t.value;
  if (t.type === 'text' && t.id && t.id.startsWith('c-')) {
    const p = document.querySelector(`input[type=color][data-for="${t.id}"]`);
    if (p && /^#[0-9a-fA-F]{6}$/.test(t.value)) p.value = t.value;
  }
});
// The language selector submits on change (no inline handlers: the CSP allows only 'self').
document.addEventListener('change', (e) => { if (e.target.matches('select[data-autosubmit]')) e.target.form.submit(); });
