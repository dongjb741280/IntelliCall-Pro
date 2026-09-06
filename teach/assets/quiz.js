/* 轻量测验引擎 —— 供所有课程复用。
   用法：renderQuiz('容器id', [ { prompt, options: [...], answer: 下标, explain } ])
   选项长度应尽量一致，避免通过排版泄露答案。 */
(function () {
  function renderQuiz(containerId, questions) {
    var root = document.getElementById(containerId);
    if (!root || !questions || !questions.length) return;

    var answered = 0;
    var scoreEl = document.createElement('div');
    scoreEl.className = 'score';

    questions.forEach(function (q, qi) {
      var box = document.createElement('div');
      box.className = 'q';

      var prompt = document.createElement('div');
      prompt.className = 'prompt';
      prompt.textContent = (qi + 1) + '. ' + q.prompt;
      box.appendChild(prompt);

      var explain = document.createElement('div');
      explain.className = 'explain';

      q.options.forEach(function (opt, oi) {
        var btn = document.createElement('button');
        btn.className = 'opt';
        btn.textContent = opt;
        btn.addEventListener('click', function () {
          if (btn.disabled) return;
          // 禁用本组所有选项
          var btns = box.querySelectorAll('.opt');
          btns.forEach(function (b) { b.disabled = true; });

          var isCorrect = (oi === q.answer);
          btn.classList.add(isCorrect ? 'correct' : 'wrong');
          if (!isCorrect) btns[q.answer].classList.add('correct');

          explain.textContent = q.explain;
          explain.classList.add('show');

          answered++;
          if (answered === questions.length) {
            var nCorrect = box.querySelectorAll('.opt.correct').length > 0 && isCorrect ? 1 : 0;
            // 逐个重算：数每个已答问题的对错
            var totalCorrect = 0;
            root.querySelectorAll('.q').forEach(function (qb) {
              var c = qb.querySelector('.opt.correct');
              // 正确答案按钮被标 correct 即答对
              var wrong = qb.querySelector('.opt.wrong');
              if (c && !wrong) totalCorrect++;
            });
            scoreEl.textContent = '完成：' + totalCorrect + ' / ' + questions.length;
            scoreEl.style.visibility = 'visible';
          }
        });
        box.appendChild(btn);
      });

      box.appendChild(explain);
      root.appendChild(box);
    });

    root.appendChild(scoreEl);
  }

  window.renderQuiz = renderQuiz;
})();
