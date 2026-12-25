# VoxArena

### AI-Powered Voice-Based Group Discussion Simulator

## 1. Product Vision

VoxArena is an AI-powered voice-based group discussion simulator that allows users to participate in discussions and debates on virtually any topic alongside AI-powered participants.

Users can create their own discussion topics or choose AI-generated topics, enter a virtual discussion arena, interact with AI participants, express their opinions, challenge opposing arguments, and improve their communication and discussion skills.

The objective is to create a realistic group discussion environment without requiring users to find other people to practise with.

**Core philosophy:** Practise real-world discussions with AI participants who simulate different personalities, opinions, knowledge levels, and discussion behaviours.

---

## 2. Problem Statement

People often lack opportunities to participate in meaningful group discussions and debates.

Finding the right group of people with different perspectives, relevant knowledge, and willingness to participate can be difficult.

This creates challenges for people who want to:

- Practise expressing their opinions confidently.
- Improve their communication and articulation skills.
- Learn to defend their arguments and respond to opposing viewpoints.
- Develop logical reasoning and critical thinking.
- Prepare for placement group discussions, MBA interviews, and other professional selection processes.
- Practise discussing unfamiliar or controversial topics.

Existing preparation methods often lack realistic, interactive discussion environments.

**VoxArena addresses this gap by providing an on-demand discussion environment with AI participants that simulate different viewpoints and behavioural patterns.**

---

## 3. Target Users

### Primary users

- College students preparing for placement group discussions.
- MBA aspirants preparing for admission interviews and GD rounds.
- Job seekers preparing for interviews and professional discussions.

### Secondary users

- Individuals who want to improve public speaking and communication.
- People interested in debating and discussing different topics.
- Individuals who want to improve critical thinking and argumentation.

---

## 4. Core User Flow

### Step 1: Enter the platform

The user lands on the VoxArena homepage and gets two options:

- Create a discussion.
- Generate a random discussion topic using AI.

### Step 2: Select a discussion topic

The user can either:

- Enter a custom discussion topic.
- Generate a topic using the AI Topic Generator.
- Select from suggested topics or predefined categories.

Possible categories:

- Current affairs.
- Technology and AI.
- Business and economics.
- Social issues.
- Abstract topics.
- Placement and interview topics.
- General debates.

### Step 3: Configure the discussion arena

Before entering the arena, the user configures the session.

**A. Discussion duration**

- 5 minutes.
- 10 minutes.

**B. Number of AI participants**

- 1 AI agent.
- 2 AI agents.
- 3 AI agents.

**C. User's discussion position**

For binary debate topics, the user selects:

- For the statement.
- Against the statement.

For open-ended group discussion topics, the user can choose an independent viewpoint without being forced into a binary position.

**D. AI agent positions**

The user can configure whether agents:

- Support the user's position.
- Oppose the user's position.
- Have independently assigned positions.

The system should ensure that the discussion contains meaningful differences in viewpoints.

### Step 4: Configure AI agent personalities

Users can customize the behaviour of participating agents.

Each agent should have configurable characteristics.

| Parameter               | Description                                                         |
| ----------------------- | ------------------------------------------------------------------- |
| Knowledge level         | How much relevant knowledge the agent possesses.                    |
| Reasoning ability       | How logically and deeply the agent argues.                          |
| Aggressiveness          | How strongly the agent challenges others.                           |
| Passiveness             | How reluctant the agent is to participate.                          |
| Participation frequency | How often the agent attempts to speak.                              |
| Argument quality        | Whether the agent provides detailed insights or generic statements. |

For the MVP, provide three presets:

- **Beginner:** Limited knowledge, basic arguments, less confidence.
- **Intermediate:** Moderate knowledge, reasonable arguments, balanced participation.
- **Advanced:** Strong reasoning, relevant examples, and challenging counterarguments.

Allow users to adjust aggressiveness independently.

The intention is to simulate different kinds of real-world participants, not simply create multiple intelligent AI chatbots.

### Step 5: Enter the discussion arena

Once configuration is complete, the user enters a virtual discussion room.

The arena consists of:

- The user.
- Selected AI participants.
- A central AI orchestrator (the judge).

The orchestrator is responsible for:

- Understanding the discussion topic and session configuration.
- Managing the discussion lifecycle.
- Coordinating AI participants.
- Managing speaking turns and interruptions.
- Ensuring agents follow their assigned positions and personalities.
- Monitoring the discussion duration.
- Collecting discussion data for evaluation.

**Important:** The orchestrator should coordinate the participants rather than actively participate as another debater.

### Step 6: Participate in the discussion

The user and AI participants interact through voice.

The system should support:

- Real-time or near-real-time speech interaction.
- Speech-to-text transcription.
- AI-generated responses.
- Text-to-speech voice output.
- Speaking-turn management.
- Controlled interruptions and disagreements.
- Session duration tracking.

Agents should behave differently depending on their configured personalities.

For example:

- An aggressive participant might challenge the user's argument.
- A passive participant might contribute only occasionally.
- A knowledgeable participant might introduce relevant statistics or examples.
- A less knowledgeable participant might make generic arguments or struggle to defend their position.

The system should simulate realistic discussion dynamics without allowing agents to produce completely irrelevant or nonsensical responses.

### Step 7: End the session

The discussion automatically ends when the configured duration expires.

The system then processes the session transcript and available audio signals to generate an evaluation report.

### Step 8: Performance evaluation

The primary objective of evaluation is to assess the user's performance.

#### User evaluation metrics

| Metric                | What it evaluates                                                        |
| --------------------- | ------------------------------------------------------------------------ |
| Communication clarity | How clearly the user expresses ideas.                                    |
| Relevance             | Whether contributions are relevant to the topic.                         |
| Logical reasoning     | Quality of arguments, reasoning, and examples.                           |
| Leadership            | Ability to initiate discussion, guide it, and contribute constructively. |
| Listening skills      | Ability to acknowledge and respond to other participants' arguments.     |
| Participation         | Frequency, consistency, and meaningfulness of contributions.             |
| Confidence            | Speech delivery, hesitation, and fluency where measurable.               |

Each metric should have:

- A score.
- A short explanation.
- Supporting examples from the discussion.
- Suggestions for improvement.

#### AI agent evaluation

Evaluate agents separately to understand whether they performed their assigned roles.

Metrics:

- Relevance of arguments.
- Consistency with assigned positions.
- Adherence to personality settings.
- Quality of reasoning.
- Participation consistency.
- Responsiveness to other participants.

This helps identify whether the simulation was realistic and useful.

---

## 5. Core Product Components

### A. Discussion Topic Generator

Generates discussion topics based on user preferences, categories, and difficulty levels.

### B. Discussion Arena

The central environment where the user and AI participants communicate through voice.

### C. AI Participants

Independent AI participants with different:

- Knowledge levels.
- Reasoning abilities.
- Viewpoints.
- Aggressiveness levels.
- Participation patterns.

### D. AI Orchestrator / Judge

The central coordination component responsible for managing the discussion.

It maintains the session context, controls participant interactions, manages turns, and collects data for evaluation.

### E. Evaluation Engine

Analyzes the discussion transcript and relevant voice signals to generate user performance scores and personalized feedback.

### F. Performance Dashboard

Displays the user's overall performance, metric-wise scores, strengths, weaknesses, and improvement suggestions.

---

## 6. Agent Architecture and Behaviour

The AI agents should not all behave like identical assistants.

Each participant should have an independent configuration and role.

An agent's behaviour should be influenced by:

1. **Knowledge level:** How much relevant information it can use.
2. **Reasoning level:** How deeply it can analyse arguments.
3. **Personality:** Aggressive, passive, neutral, or assertive.
4. **Viewpoint:** Supporting, opposing, or independently analysing the topic.
5. **Participation style:** Frequent speaker, occasional contributor, or reactive participant.

The system should allow users to control the overall difficulty of the discussion.

For example:

**Scenario: Should AI replace human jobs?**

- Agent 1: Strongly supports AI adoption, highly knowledgeable, assertive.
- Agent 2: Opposes excessive AI adoption, moderately knowledgeable, aggressive.
- Agent 3: Neutral, limited knowledge, passive.

This creates a more realistic discussion environment where the user must adapt to different participants.

---

## 7. Non-Functional Requirements

- Low latency during voice interactions.
- Reliable speech recognition.
- Natural-sounding AI voices.
- Consistent agent personalities throughout a session.
- Accurate session timing and turn management.
- Modular architecture.
- Graceful handling of speech recognition and generation failures.
- Ability to save transcripts and evaluation reports.
- Responsive user interface.

---

## 8. MVP Scope — Hackathon Version

The initial release should prioritize a working end-to-end experience.

### Must-have features

1. Create a custom discussion topic.
2. AI-generated topic selection.
3. Configure 1–3 AI participants.
4. Configure user and agent positions.
5. Configure agent difficulty and aggressiveness.
6. Voice-based discussion.
7. Basic orchestrator for participant coordination.
8. 5-minute and 10-minute sessions.
9. Automatic session termination.
10. Transcript generation.
11. AI-powered user evaluation report.

### Future enhancements

- More than three AI participants.
- More sophisticated agent personalities.
- Dynamic difficulty adjustment.
- Natural interruption handling.
- Multiple languages and accents.
- Historical performance tracking.
- Personalized practice plans.
- Real-time performance analytics.
- Customizable agent voices.
- Open-ended, non-binary group discussions.

---

## 9. Technology Stack

The technology stack is intentionally left open for technical evaluation.

The selected stack should support:

- Real-time or near-real-time voice communication.
- Speech-to-text.
- LLM-based agent reasoning.
- Text-to-speech.
- Multi-agent orchestration.
- Session management.
- Transcript storage and evaluation.

Prefer technologies that reduce integration time and allow us to deliver a working MVP within the hackathon timeline.

---

## 10. Constraints and Development Principles

- Build an MVP suitable for a hackathon.
- Prioritize functionality over complexity.
- Keep the architecture modular and maintainable.
- Avoid unnecessary dependencies.
- Do not over-engineer the multi-agent architecture.
- Use mock data wherever real integrations are not essential.
- Prioritize the core voice discussion experience.
- Ensure the evaluation report is meaningful and backed by discussion evidence.

---

## 11. Product Success Criteria

The MVP should be considered successful if a user can:

1. Create or generate a discussion topic.
2. Configure AI participants and their behaviours.
3. Enter a discussion arena.
4. Participate in a voice-based discussion with AI agents.
5. Complete a timed discussion.
6. Receive a meaningful evaluation report with actionable feedback.

**The ultimate goal is not to make AI agents win debates. It is to create realistic discussion experiences that help users become better communicators, thinkers, and participants.**
