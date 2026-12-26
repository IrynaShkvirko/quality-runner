/*
 * The question a run waits on: pick an answer or write one.
 *
 * Adapted from jarvis-agent, `web/src/features/chat/messages/QuestionCard.tsx` at commit 741cd75,
 * Copyright (c) 2026 Ivan Lapa, MIT License.
 */
import { useState, type FormEvent } from 'react';
import type { Question } from './api';
import { Markdown } from './components/Markdown';

interface QuestionCardProps {
  question: Question;
  disabled: boolean;
  onAnswer: (answer: string) => void;
}

export function QuestionCard({ question, disabled, onAnswer }: QuestionCardProps) {
  const [text, setText] = useState('');

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onAnswer(text.trim());
  };

  return (
    <article className="question" aria-label="Question">
      <h2>Decision</h2>
      <Markdown>{question.question}</Markdown>
      <div className="question-options" role="group" aria-label="Options">
        {question.options.map((option) => (
          <button key={option} type="button" className="secondary" disabled={disabled} onClick={() => onAnswer(option)}>
            {option}
          </button>
        ))}
      </div>
      <form className="token-form" onSubmit={submit}>
        <input
          aria-label="Your answer"
          placeholder="Or answer in your own words"
          value={text}
          disabled={disabled}
          onChange={(event) => setText(event.target.value)}
        />
        <button className="primary" disabled={disabled || !text.trim()}>
          Answer
        </button>
      </form>
    </article>
  );
}
