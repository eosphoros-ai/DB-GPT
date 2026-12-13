export function downloadChartCanvas(canvas?: HTMLCanvasElement | null, name = 'Chart') {
  if (!canvas) return;
  const link = document.createElement('a');
  link.download = `${name}.png`;
  link.href = canvas.toDataURL('image/png');
  link.click();
}
