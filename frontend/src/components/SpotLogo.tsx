/**
 * Spot logo — renders the authoritative SVG from assets/brand/spot_logo.svg.
 * The path data is reproduced here exactly as the source file.
 * Do NOT modify the path data without updating the source asset.
 */
interface SpotLogoProps {
  className?: string
  /** Fill color — defaults to current color (inherit from parent) */
  fill?: string
  size?: number
}

export function SpotLogo({ className, fill = 'currentColor', size = 40 }: SpotLogoProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 409 333"
      width={size}
      height={size}
      className={className}
      aria-label="Spot logo"
      role="img"
    >
      <path
        fill={fill}
        fillRule="evenodd"
        d="M 59,27 47,49 45,70 51,91 60,107 41,129 31,151 28,165 24,216 19,232 8,252 1,297 1,308 3,311 40,310 39,301 28,291 32,269 42,251 69,219 78,202 85,183 96,193 105,205 104,221 94,252 94,262 113,300 118,305 150,306 150,302 147,296 133,285 125,266 127,253 115,224 116,222 147,269 165,289 167,289 169,275 171,275 172,287 177,304 184,313 191,317 243,328 254,332 287,332 293,329 290,319 281,313 257,308 217,293 224,289 229,289 257,297 263,297 315,313 329,315 347,323 408,322 405,314 399,308 389,304 349,297 324,283 307,271 297,274 272,274 265,272 254,265 240,280 239,277 249,243 261,259 272,264 299,263 308,255 312,247 312,239 304,221 303,214 311,213 315,201 314,186 310,174 314,173 324,178 334,189 336,189 342,176 341,166 328,156 312,150 299,151 291,159 281,156 257,156 247,158 237,151 224,151 210,159 202,168 202,176 209,188 212,188 225,175 230,174 224,197 214,201 209,200 196,186 193,178 194,164 185,152 167,120 156,108 138,96 125,91 110,88 87,89 81,79 78,68 78,58 80,49 86,37 103,19 125,5 126,2 123,0 116,0 88,7 74,14 Z"
      />
    </svg>
  )
}
