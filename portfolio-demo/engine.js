const stopWords = new Set((
  'a an and are as at be by can could did do does for from how i in is it me of on or should than that ' +
  'the their these they this to was were what when where which who why will with would you your'
).split(' '));

export function terms(text) {
  return (text.toLowerCase().match(/[a-z\d]+/g) ?? [])
    .filter(word => !stopWords.has(word))
    .map(word => word.length > 4 && word.endsWith('s') ? word.slice(0, -1) : word);
}

function termCounts(words) {
  const counts = new Map();
  for (const word of words) counts.set(word, (counts.get(word) ?? 0) + 1);
  return counts;
}

export function buildIndex(sources) {
  const documents = sources.flatMap((source, sourceId) => source.passages.map((passage, passageId) => ({
    ...passage, sourceId, passageId, counts: termCounts(terms(passage.text)),
  })));
  const frequencies = termCounts(documents.flatMap(document => Array.from(document.counts.keys())));
  const idf = word => Math.log((1 + documents.length) / (1 + (frequencies.get(word) ?? 0))) + 1;
  return documents.map(document => {
    const vector = new Map(Array.from(document.counts, ([word, count]) => [word, (1 + Math.log(count)) * idf(word)]));
    return { ...document, vector, norm: Math.hypot(...vector.values()), idf };
  });
}

export function retrieve(index, question, method = 'tfidf') {
  if (!index.length) return [];
  const query = [...termCounts(terms(question))];
  const weightedQuery = query.map(([word, count]) => [word, (1 + Math.log(count)) * index[0].idf(word)]);
  const queryNorm = Math.hypot(...weightedQuery.map(([, weight]) => weight));
  return index.map(passage => {
    const matches = query.filter(([word]) => passage.counts.has(word)).length;
    const score = method === 'overlap' ? matches : weightedQuery.reduce(
      (sum, [word, weight]) => sum + weight * (passage.vector.get(word) ?? 0), 0,
    ) / ((passage.norm * queryNorm) || 1);
    return { ...passage, matches, score };
  }).filter(result => result.matches > 0).sort((left, right) => right.score - left.score);
}

export function findAnswer(index, question) {
  const [best] = retrieve(index, question);
  const queryTerms = new Set(terms(question));
  if (!best || best.matches < Math.min(2, queryTerms.size) || best.score < 0.06) return null;
  const sentences = best.text.match(/[^.!?]+[.!?]*/g) ?? [best.text];
  const scored = sentences.map(sentence => ({
    sentence: sentence.trim(),
    score: [...new Set(terms(sentence))].reduce((score, word) => score + (queryTerms.has(word) ? best.idf(word) : 0), 0),
  }));
  scored.sort((left, right) => right.score - left.score);
  return { excerpt: scored[0].sentence, sourceId: best.sourceId, passageId: best.passageId };
}

export function draftPlan(sources, index, goal, days, minutes) {
  const ranked = retrieve(index, goal);
  const sourceIds = [...new Set([...ranked.map(passage => passage.sourceId), ...sources.keys()])];
  const actions = ['Read and take notes on', 'Write a short explanation of', 'Test your recall of'];
  return Array.from({ length: days }, (_, day) => ({
    title: `${actions[day % actions.length]} ${sources[sourceIds[day % sourceIds.length]].title}`,
    minutes,
    done: false,
  }));
}

export function evaluate(index, cases) {
  const answerable = cases.filter(([, expected]) => expected.length > 0);
  return ['overlap', 'tfidf'].map(method => {
    let precision = 0;
    let reciprocalRank = 0;
    for (const [question, expected] of answerable) {
      const ids = [...new Set(retrieve(index, question, method).map(passage => passage.sourceId))];
      const top = ids.slice(0, 3);
      precision += top.filter(id => expected.includes(id)).length / 3;
      const rank = top.findIndex(id => expected.includes(id));
      if (rank >= 0) reciprocalRank += 1 / (rank + 1);
    }
    return { method, precision: precision / answerable.length, reciprocalRank: reciprocalRank / answerable.length };
  });
}
