const visual = document.getElementById('visual');
const scene = document.getElementById('scene');
const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)');
const pointerPreference = window.matchMedia('(hover: hover) and (pointer: fine)');
if (visual && scene) {
  visual.addEventListener('pointermove', event => {
    if (motionPreference.matches || !pointerPreference.matches) return;
    const rect = visual.getBoundingClientRect();
    const x = (event.clientX - rect.left) / rect.width - .5;
    const y = (event.clientY - rect.top) / rect.height - .5;
    scene.style.transform = `translate(${x * 18}px, ${y * 14}px) rotate(${x * 2}deg)`;
  });
  visual.addEventListener('pointerleave', () => { scene.style.transform = ''; });
  motionPreference.addEventListener('change', () => { if (motionPreference.matches) scene.style.transform = ''; });
}
const examples = {
  owner: {answer:'Maya Rao manages the Cedar project.', title:'Cedar project brief', detail:'Project ownership and launch', passage:'“Maya Rao manages the Cedar project. Cedar launches on 14 March 2027.”'},
  launch: {answer:'Cedar launches on 14 March 2027.', title:'Cedar project brief', detail:'Project ownership and launch', passage:'“Maya Rao manages the Cedar project. Cedar launches on 14 March 2027.”'},
  hours: {answer:'The Atlas support desk closes at 17:00 UTC on weekdays.', title:'Atlas support handbook', detail:'Support hours', passage:'“The Atlas support desk is open from 09:00 to 17:00 UTC, Monday through Friday.”'}
};
const chips = document.querySelectorAll('[data-example]');
const passage = document.getElementById('passage');
chips.forEach(chip => chip.addEventListener('click', () => {
  const example = examples[chip.dataset.example];
  chips.forEach(item => { const active = item === chip; item.classList.toggle('is-active', active); item.setAttribute('aria-pressed', String(active)); });
  const answer = document.getElementById('answer-text');
  answer.firstChild.textContent = example.answer;
  document.getElementById('source-title').textContent = example.title;
  document.getElementById('source-detail').textContent = example.detail;
  document.getElementById('source-text').textContent = example.passage;
  passage.classList.remove('is-highlighted');
}));
document.getElementById('citation').addEventListener('click', () => {
  passage.classList.toggle('is-highlighted');
  passage.setAttribute('tabindex', '-1');
  passage.focus({preventScroll: true});
});
