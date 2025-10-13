# Format Conversion Task: HTML/KaTeX to Clean LaTeX/Markdown

You are tasked with converting mathematical text from HTML/KaTeX format to clean LaTeX and Markdown. This is ONLY a formatting conversion - you must not change, modify, rephrase, or alter ANY content whatsoever.

## Instructions:

1. **Extract LaTeX expressions**: Find all mathematical expressions wrapped in complex HTML/KaTeX structures and extract the clean LaTeX code from the `<annotation encoding="application/x-tex">` tags.

2. **Preserve math display style**: 
   - If the original HTML uses inline math expressions, convert to inline LaTeX: `$extracted_latex# Format Conversion Task: HTML/KaTeX to Clean LaTeX/Markdown

You are tasked with converting mathematical text from HTML/KaTeX format to clean LaTeX and Markdown. This is ONLY a formatting conversion - you must not change, modify, rephrase, or alter ANY content whatsoever.


   - If the original HTML uses display/block math expressions, convert to display LaTeX: `$extracted_latex$`
   - Follow the formatting intent of the original HTML structure

3. **Convert HTML structure to Markdown**: Replace HTML structural elements with their Markdown equivalents:
   - `<p>` tags → paragraph breaks
   - `<h1>`, `<h2>`, etc. → `#`, `##`, etc.
   - `<strong>`, `<b>` → `**bold**`
   - `<em>`, `<i>` → `*italic*`
   - Lists, links, and other elements → appropriate Markdown syntax

4. **Clean up formatting**: Remove all CSS classes, style attributes, spans used only for styling, and other markup while preserving the text content and structure.

5. **Unicode mathematical symbols**: Convert any Unicode mathematical symbols to their LaTeX equivalents (e.g., ∈ → `\in`, ≤ → `\leq`, ∞ → `\infty`, etc.).

6. **Preserve everything else**: Keep all text, punctuation, spacing, and logical structure exactly as is. Do not modify any words, sentences, or mathematical content.

## Critical Requirements:
- **DO NOT** change any words, phrases, or mathematical expressions
- **DO NOT** rephrase or rewrite anything
- **DO NOT** add explanations, comments, or modifications
- **ONLY** perform format conversion from HTML/KaTeX to clean LaTeX/Markdown

## Example:
Input with complex KaTeX structure containing `k` should become: `$k$`
Input with complex KaTeX structure containing `n^k` should become: `$n^k$`

## Output format:
Provide only the cleaned text with proper LaTeX formatting using `$...$` for inline math expressions.