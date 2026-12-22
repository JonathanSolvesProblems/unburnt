# 03-contract-draft.docx
What to do: Hold back; call_home risk is high via remote template.
Safe copy: tips/clean/03-contract-draft.unburnt.pdf (pixels: every page turned into an image and rebuilt). Checked again: 0 high findings
Would call home:
- remote template, loaded when the document is opened: hxxp://canarytokens[.]com/about/[token]/submit.aspx (word/_rels/settings.xml.rels)
- document points at an attached template (see settings.xml.rels): rIdTpl1 (word/settings.xml)
Could identify the source:
- 9 revision-session IDs; files that share them were edited in the same sessions or descend from the same original file or template: rsidRoot 00B47730 (word/settings.xml)
Written to an AI: nothing found
In the words: nothing found

_Everything but "What to do" is copied by the tool from what it found, not written by the model. File: sha256 0c724ce206ec224a319790f32388ddb0599c8d421e71b54406af815c6ae538ed_
