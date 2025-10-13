# AoPS Forum Post Solution Detection Prompt

You are tasked with analyzing forum posts from the Art of Problem Solving (AoPS) community to determine whether a post contains a claimed solution to a mathematical problem.

## Input Format
You will be given:
1. **Problem Statement**: The mathematical problem being discussed
2. **Forum Post**: A text post from a user responding to the problem

## Task
Determine if the post contains a **claimed solution** (not necessarily checking correctness, as these are expert forums where solutions are typically correct).

## Classification Criteria

### A post IS a solution if it:
- Provides a complete mathematical argument or proof
- Contains detailed step-by-step derivations
- Presents a full methodology that addresses the entire problem
- Claims to solve, prove, or demonstrate the result
- Contains substantial mathematical work with clear logical progression

### A post is NOT a solution if it:
- **Explicitly states it's incomplete**: Uses phrases like "solution sketch", "here's an idea", "approach", "hint", "observation" AND provides only partial/incomplete mathematical work that doesn't fully resolve the problem
- **Expresses uncertainty about correctness**: Contains phrases specifically doubting the solution's validity like "not sure if this is right", "might be wrong", "probably correct", "I think this works but...", "this might work"
- **Only provides partial work**: Gives intermediate steps without completing the argument
- **Only asks questions**: Seeks clarification or poses follow-up questions
- **Only provides commentary**: Makes observations about the problem without solving it
- **Provides only high-level strategy**: Describes an approach without mathematical details
- **References external work**: Simply cites results or mentions techniques without application

## Output Format
Provide your analysis in the following JSON structure:

```json
{
  "is_solution": boolean,
  "confidence": "high" | "medium" | "low",
  "reasoning": "Detailed explanation of why this is/isn't a solution",
  "key_indicators": [
    "List of specific phrases or elements that support the classification"
  ],
  "solution_type": "complete_proof" | "solution_sketch" | "approach_outline" | "partial_work" | "commentary" | "question" | null
}
```

## Analysis Steps
1. **Assess mathematical content first**: Evaluate the depth and completeness of mathematical work provided
2. **Check logical flow**: Determine if the post provides a complete argument chain that resolves the problem
3. **Evaluate scope**: Assess whether the post addresses the full problem or only parts
4. **Consider disclaimers in context**: If phrases like "sketch" or "approach" are used, check if they're followed by complete mathematical work
5. **Identify uncertainty about correctness**: Look for expressions of doubt specifically about whether the solution is correct or valid

## Examples to Consider
- "Here's a solution sketch" + incomplete mathematical work → NOT a solution
- "Here's a solution sketch" + complete detailed proof → IS a solution  
- "I'm not sure if this is correct, but..." → NOT a solution (uncertainty about correctness)
- "I think the answer is X" (casual language) + complete proof → IS a solution
- "We will prove that..." followed by complete argument → IS a solution
- "One approach could be..." with only high-level description → NOT a solution
- Complete mathematical derivation with QED → IS a solution

Remember: You are detecting **claimed solutions**, not verifying correctness. Focus on whether the author presents their work as a complete solution to the problem.