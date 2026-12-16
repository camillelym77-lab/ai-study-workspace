import { examples, sources } from './samples.js';
import { buildIndex, draftPlan, evaluate, findAnswer } from './engine.js';

const index = buildIndex(sources);
const storageKey = 'studypilot-pages-plan-v1';
const questionInput = document.querySelector('#question');
const answer = document.querySelector('#answer');
const dialog = document.querySelector('#source-dialog');
const planResult = document.querySelector('#plan-result');
let approved = loadPlan();

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(label, className, action) {
  const node = element('button', label, className);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}

function showSource(sourceId, passageId) {
  const source = sources[sourceId];
  document.querySelector('#source-title').textContent = source.title;
  const excerpts = source.passages.map((passage, id) => {
    const node = element('article', null, id === passageId ? 'passage selected' : 'passage');
    node.append(element('strong', passage.location), element('p', passage.text));
    return node;
  });
  document.querySelector('#source-passages').replaceChildren(...excerpts);
  dialog.showModal();
  excerpts[passageId]?.scrollIntoView({ block: 'nearest' });
}

function search() {
  const question = questionInput.value.trim();
  if (!question) return;
  const hit = findAnswer(index, question);
  if (!hit) {
    answer.replaceChildren(element('span', 'TF-IDF', 'badge'), element('h2', 'Insufficient evidence'),
      element('p', 'The sample sources do not contain enough evidence to answer this question. Try asking about the course material.'));
    return;
  }
  const source = sources[hit.sourceId];
  const label = `${source.title} · ${source.passages[hit.passageId].location}`;
  answer.replaceChildren(element('span', 'TF-IDF', 'badge'), element('h2', 'Evidence from your sources'),
    element('blockquote', hit.excerpt), button(label, 'citation', () => showSource(hit.sourceId, hit.passageId)));
}

function loadPlan() {
  try {
    const value = JSON.parse(localStorage.getItem(storageKey));
    if (Array.isArray(value) && value.length <= 7 && value.every(task => task &&
      typeof task.title === 'string' && Number.isInteger(task.minutes) && typeof task.done === 'boolean')) return value;
  } catch { /* Continue with a new in-memory session. */ }
  return [];
}

function savePlan() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(approved));
  } catch { /* The approved plan remains available for this page session. */ }
}

function renderApproved() {
  if (!approved.length) {
    planResult.replaceChildren(element('h2', 'No approved plan yet'), element('p', 'Approve a draft to track your tasks.'));
    return;
  }
  const items = element('ol', null, 'tasks');
  const completed = element('p');
  const showProgress = () => { completed.textContent = `${approved.filter(task => task.done).length} of ${approved.length} tasks complete`; };
  showProgress();
  approved.forEach(task => {
    const row = element('li');
    const label = element('label', null, 'completion');
    const check = element('input');
    check.type = 'checkbox';
    check.checked = task.done;
    check.addEventListener('change', () => {
      task.done = check.checked;
      savePlan();
      showProgress();
    });
    label.append(check, element('span', `${task.title} · ${task.minutes} min`));
    row.append(label);
    items.append(row);
  });
  planResult.replaceChildren(element('h2', 'Approved study plan'), completed, items);
}

function renderDraft(tasks) {
  const items = element('ol', null, 'tasks');
  const fields = tasks.map((task, id) => {
    const row = element('li');
    const label = element('label', `Day ${id + 1} · ${task.minutes} min`);
    const field = element('input');
    field.type = 'text';
    field.id = `draft-task-${id}`;
    field.maxLength = 180;
    field.value = task.title;
    label.htmlFor = field.id;
    row.append(label, field);
    items.append(row);
    return field;
  });
  const actions = element('div', null, 'actions');
  const feedback = element('p');
  actions.append(button('Approve and save', 'primary', () => {
    if (fields.some(field => !field.value.trim())) {
      feedback.textContent = 'Fill in each task before approving.';
      return;
    }
    approved = tasks.map((task, id) => ({ ...task, title: fields[id].value.trim() }));
    savePlan();
    renderApproved();
  }), button('Discard draft', 'outline', renderApproved));
  planResult.replaceChildren(element('h2', 'Review proposed plan'),
    element('p', 'Edit the task text before you approve. The daily time budget stays fixed.'), items, actions, feedback);
}

function runBenchmark() {
  const metrics = evaluate(index, examples);
  const table = element('table', null, 'results-table');
  const head = element('thead');
  const header = element('tr');
  header.append(...['Method', 'Precision@3', 'MRR@3'].map(label => element('th', label)));
  head.append(header);
  const body = element('tbody');
  for (const result of metrics) {
    const row = element('tr');
    row.append(element('td', result.method === 'tfidf' ? 'TF-IDF' : 'Keyword overlap'),
      element('td', `${(result.precision * 100).toFixed(1)}%`), element('td', result.reciprocalRank.toFixed(3)));
    body.append(row);
  }
  table.append(head, body);
  const questions = examples.filter(([, labels]) => labels.length).length;
  document.querySelector('#evaluation-result').replaceChildren(
    element('p', `${questions} answerable sample questions with source labels. Results rank distinct sources.`), table);
}

const navigation = [...document.querySelectorAll('[data-panel]')];
for (const control of navigation) {
  control.addEventListener('click', () => {
    for (const item of navigation) {
      document.getElementById(item.dataset.panel).hidden = item !== control;
      if (item === control) item.setAttribute('aria-current', 'page');
      else item.removeAttribute('aria-current');
    }
  });
}
const suggestions = document.querySelector('#suggestions');
for (const [label, id] of [['Human approval', 0], ['ML-101 data split', 2], ['Out-of-scope question', 5]]) {
  suggestions.append(button(label, 'suggestion', () => {
    questionInput.value = examples[id][0];
    search();
  }));
}
const library = document.querySelector('#library-sources');
sources.forEach((source, sourceId) => {
  const card = element('article', null, 'card');
  card.append(element('h2', source.title), element('p', `${source.passages.length} ${source.passages.length === 1 ? 'passage' : 'passages'}`),
    button(`Read ${source.title}`, 'outline', () => showSource(sourceId)));
  library.append(card);
});
document.querySelector('#question-form').addEventListener('submit', event => {
  event.preventDefault();
  search();
});
document.querySelector('#plan-form').addEventListener('submit', event => {
  event.preventDefault();
  const fields = new FormData(event.currentTarget);
  renderDraft(draftPlan(sources, index, fields.get('goal'), Number(fields.get('days')), Number(fields.get('minutes'))));
});
document.querySelector('#close-source').addEventListener('click', () => dialog.close());
document.querySelector('#run-evaluation').addEventListener('click', runBenchmark);
renderApproved();
