// Text written by other people. Touches nothing itself; tested in node.

// Showing a picture would load it from its address, which tells its owner that and when it was read. A link loads nothing until it is clicked.
export const linksOnly = text => String(text ?? "").replace(/!+\[\s*\]/g, "[image]").replace(/!+\[/g, "[");
