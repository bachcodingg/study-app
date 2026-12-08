# Interviews and lecturer emails

Half of Gate 1 is about students, not marking: **at least 5 of 8 must already use mocks or past
papers.** If they do not, an app that marks past papers solves nobody's problem.

## Eight conversations of 15 minutes

Choose students who sat a maths or statistics exam in the last six months. Include some you do not
know. Do not describe the app until the end, or people will be polite about it.

1. *"Show me how you prepared for your last exam."* Ask to see the actual notes, files and apps.
2. *"What did you do on the last three days?"*
3. *"How did you know whether you were ready?"*
4. *"When you did a practice question, how did you find out if it was right?"*
5. *"What was the most annoying part?"*
6. *"What have you paid for, or tried and given up on?"*

Count **uses past papers** as *yes* only if they solved at least one past or mock exam question on
paper for that exam. Reading the solutions does not count.

Record them in `data/interviews.csv`, without names. This file is never committed.

```csv
student,uses_past_papers,note
1,yes,"three past papers, compared with a friend"
2,no,"reread the slides"
```

## Email to three lecturers

> Subject: May students practise with your past exams?
>
> Dear …,
>
> I am a student building a tool with which students practise exam questions on paper and get
> their working marked step by step. It only uses material whose owner agrees.
>
> May I use past exams of [course] for this, in a trial with about 20 students this spring? They
> would not be published or passed on, and I would remove them whenever you ask. In return I can
> send you an anonymous summary of the steps at which students lose marks.
>
> Kind regards,
> …

Keep the reply. Without a clear yes, do not use the material.
