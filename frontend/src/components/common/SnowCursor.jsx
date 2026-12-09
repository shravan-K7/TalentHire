import { useEffect, useRef } from 'react';

function SnowCursor() {
  const canvasRef = useRef(null);

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const coarsePointer = window.matchMedia?.('(pointer: coarse)').matches;
    if (reducedMotion || coarsePointer) return undefined;

    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    if (!ctx) return undefined;

    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const handleResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    window.addEventListener('resize', handleResize);

    const flakes = [];
    let lastSpawn = 0;

    const handleMouseMove = (e) => {
      const now = performance.now();
      if (now - lastSpawn < 36) return;
      lastSpawn = now;

      if (flakes.length >= 26) flakes.shift();
      flakes.push({
        x: e.clientX + (Math.random() - 0.5) * 16,
        y: e.clientY + (Math.random() - 0.5) * 8,
        r: 4.5 + Math.random() * 3.5,
        vy: 0.7 + Math.random() * 0.85,
        vx: (Math.random() - 0.5) * 0.45,
        rot: Math.random() * Math.PI * 2,
        vr: (Math.random() - 0.5) * 0.03,
        phase: Math.random() * Math.PI * 2,
        life: 1,
        decay: 0.013 + Math.random() * 0.009,
      });
    };
    window.addEventListener('mousemove', handleMouseMove, { passive: true });

    const drawSnowCrystal = (x, y, r, rot, alpha) => {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(rot);
      ctx.strokeStyle = `rgba(255, 255, 255, ${alpha.toFixed(3)})`;
      ctx.lineWidth = 1.05;
      ctx.lineCap = 'round';

      ctx.beginPath();
      for (let k = 0; k < 6; k += 1) {
        const angle = (k * Math.PI) / 3;
        const cos = Math.cos(angle);
        const sin = Math.sin(angle);

        // Main crystal arm
        ctx.moveTo(0, 0);
        ctx.lineTo(cos * r, sin * r);

        // Minimal V-shaped side crystal branches at ~62% along the arm
        const bx = cos * r * 0.62;
        const by = sin * r * 0.62;
        const branchLen = r * 0.34;
        const leftA = angle - Math.PI / 4;
        const rightA = angle + Math.PI / 4;

        ctx.moveTo(bx, by);
        ctx.lineTo(bx + Math.cos(leftA) * branchLen, by + Math.sin(leftA) * branchLen);
        ctx.moveTo(bx, by);
        ctx.lineTo(bx + Math.cos(rightA) * branchLen, by + Math.sin(rightA) * branchLen);
      }
      ctx.stroke();
      ctx.restore();
    };

    let rafId = 0;
    const render = () => {
      ctx.clearRect(0, 0, width, height);

      for (let i = flakes.length - 1; i >= 0; i -= 1) {
        const f = flakes[i];
        f.phase += 0.05;
        f.x += f.vx + Math.sin(f.phase) * 0.28;
        f.y += f.vy;
        f.rot += f.vr;
        f.life -= f.decay;

        if (f.life <= 0 || f.y > height + 14) {
          flakes.splice(i, 1);
          continue;
        }

        drawSnowCrystal(f.x, f.y, f.r, f.rot, f.life * 0.65);
      }

      rafId = requestAnimationFrame(render);
    };
    rafId = requestAnimationFrame(render);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener('resize', handleResize);
      window.removeEventListener('mousemove', handleMouseMove);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      style={{
        position: 'fixed',
        inset: 0,
        width: '100vw',
        height: '100vh',
        pointerEvents: 'none',
        zIndex: 9999,
      }}
    />
  );
}

export default SnowCursor;
