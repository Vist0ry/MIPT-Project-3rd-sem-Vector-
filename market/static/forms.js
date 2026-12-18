// Форма поиска и загрузка вакансий
const form = document.querySelector('#search');
if (form) {
  const button = form.querySelector('button[type=submit]');
  const initial = button.textContent;
  const details = document.querySelector('#skills');
  const summary = details.querySelector('summary');
  const boxes = Array.from(form.querySelectorAll('[name=skill]'));
  const message = document.querySelector('#validation');
  const selected = () => boxes.filter(box => box.checked);
  const max = Number(form.dataset.maxSkills);

  function refresh() {
    const current = selected();
    const names = current.map(box => box.value);
    const text = names.join(', ') || 'Любые навыки';
    document.querySelector('#picked').textContent = text;
    summary.title = text;
    document.querySelector('#total').textContent = 'Выбрано ' + names.length + ' из ' + max;
    boxes.forEach(box => { box.disabled = !box.checked && names.length >= max; });
    form.querySelectorAll('[data-for]').forEach(label => {
      label.hidden = label.dataset.for !== form.elements.source.value;
      label.querySelector('select').disabled = label.hidden;
    });
    message.hidden = true;
  }
  function closeMenu() {
    details.open = false;
    summary.focus({preventScroll:true});
  }

  details.addEventListener('toggle', () => {
    if (!details.open) return;
    const bottom = details.querySelector('.menu').getBoundingClientRect().bottom;
    if (bottom > window.innerHeight - 12) {
      window.scrollBy(0, bottom - window.innerHeight + 12);
    }
  });
  form.addEventListener('change', refresh);
  document.querySelector('#done').onclick = closeMenu;
  document.querySelector('#clear').onclick = () => {
    boxes.forEach(box => box.checked = false);
    refresh();
  };
  document.addEventListener('click', event => {
    if (!details.contains(event.target)) details.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && details.open) closeMenu();
  });
  form.addEventListener('submit', event => {
    if (!selected().length && !form.elements.role.value && !form.elements.demo) {
      event.preventDefault();
      message.hidden = false;
      summary.focus();
      return;
    }
    details.open = false;
    button.disabled = true;
    button.textContent = 'Ищем…';
  });
  window.addEventListener('pageshow', () => {
    button.disabled = false;
    button.textContent = initial;
    refresh();
  });
  refresh();
}
document.querySelectorAll('.remove').forEach(form => {
  form.addEventListener('submit', event => {
    if (!confirm('Удалить вакансию вместе с заметкой?')) event.preventDefault();
  });
});

// Загрузка результатов без перезагрузки страницы
const waiting = document.querySelector('[data-results]');
if (waiting) {
  const block = document.getElementById('job-results');
  fetch(waiting.dataset.results, {cache:'no-store'})
    .then(response => {
      if (!response.ok) throw new Error('HTTP ' + response.status);
      return response.text();
    })
    .then(html => {
      const doc = new DOMParser().parseFromString(html, 'text/html');
      const results = doc.getElementById('job-results');
      if (!results || results.querySelector('[data-results]')) throw new Error('format');
      block.replaceChildren(...results.childNodes);
    })
    .catch(() => {
      waiting.querySelector('h2').textContent = 'Не удалось загрузить список';
      waiting.querySelector('p').hidden = false;
      waiting.querySelector('p').textContent = 'Проверьте, открыто ли окно «Вектора».';
    });
}
