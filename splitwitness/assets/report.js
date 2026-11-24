(() => {
  const controls = Array.from(document.querySelectorAll('[data-choice]'));
  const rows = Array.from(document.querySelectorAll('tr[data-rule]'));
  const counter = document.getElementById('retained');
  const suffix = counter.textContent.split(' · ')[1];
  for (const button of controls) {
    button.addEventListener('click', () => {
      const selected = button.dataset.choice;
      for (const control of controls) control.setAttribute('aria-pressed', String(control === button));
      for (const row of rows) row.hidden = selected !== 'all' && row.dataset.rule !== selected;
      const visible = rows.filter(row => !row.hidden).length;
      document.getElementById('empty').hidden = visible > 0;
      counter.textContent = visible.toLocaleString('en-US') + ' visible · ' + suffix;
    });
  }
})();
