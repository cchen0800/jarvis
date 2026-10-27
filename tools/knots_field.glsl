// Soft knots: the moving gradient behind the knots, shared by the theme's
// own shader (tools/glow_themes.json, "Soft knots") and the knots' shader
// (tools/knots.js), so a knot is lit in the colour behind it.
// tools/glow_themes.py writes it in where a shader says #KNOTS, after
// CHANGE, CROSS, LEAN, WAVE, EASE and ks() from data/knots.json.
//
// field(q, s) is the colour at q (0..1 across, 0..1 up) at s seconds into
// the hour on the TV's own clock. The six stops slide from left to right:
// each comes in at the left edge, crosses the screen in CHANGE x CROSS
// seconds and leaves at the right edge. The left lamp wears the left edge
// and the right lamp the right edge (homectl/themebeats.py, which works out
// the same knotPhase()). One stop glides into the next round the colour
// wheel the short way, as the bulbs' halfway colours are mixed.
vec3 lin(vec3 c){return pow(max(c,0.),vec3(2.2));}
vec3 srgb(vec3 c){return pow(max(c,0.),vec3(1./2.2));}
vec3 lab(vec3 c){c=lin(c);
float l=pow(max(.4122214708*c.r+.5363325363*c.g+.0514459929*c.b,0.),1./3.);
float m=pow(max(.2119034982*c.r+.6806995451*c.g+.1073969566*c.b,0.),1./3.);
float s=pow(max(.0883024619*c.r+.2817188376*c.g+.6299787005*c.b,0.),1./3.);
return vec3(.2104542553*l+.7936177850*m-.0040720468*s,1.9779984951*l-2.4285922050*m+.4505937099*s,.0259040371*l+.7827717662*m-.8086757660*s);}
vec3 unlab(vec3 c){float l=c.x+.3963377774*c.y+.2158037573*c.z,m=c.x-.1055613458*c.y-.0638541728*c.z,s=c.x-.0894841775*c.y-1.2914855480*c.z;
l=l*l*l;m=m*m*m;s=s*s*s;
return srgb(vec3(4.0767416621*l-3.3077115913*m+.2309699292*s,-1.2684380046*l+2.6097574011*m-.3413193965*s,-.0041960863*l-.7034186147*m+1.7076147010*s));}
// Round the colour wheel, the short way: never through grey.
vec3 wheelLab(vec3 A,vec3 B,float f){float ha=atan(A.z,A.y),hb=atan(B.z,B.y);
float d=mod(hb-ha+3.14159265,6.2831853)-3.14159265,hu=ha+d*f,ch=mix(length(A.yz),length(B.yz),f);
return vec3(mix(A.x,B.x,f),ch*cos(hu),ch*sin(hu));}
// Which stop, counted from the start of the hour, is at q at s seconds.
// The front between two stops leans (the top is ahead, so a colour runs
// down each lamp) and bends in the middle of the screen only, so the two
// edges keep exact time with the lamps.
float knotPhase(vec2 q,float s){
float x=q.x-(q.y-.5)*LEAN+WAVE*sin(3.14159265*clamp(q.x,0.,1.))*sin(6.2831853*s/300.+q.y*2.6);
return s/CHANGE-x*CROSS;}
vec3 field(vec2 q,float s){
float ph=knotPhase(q,s),i=floor(ph),f=ph-i;
f=mix(f,f*f*(3.-2.*f),EASE);
vec3 c=wheelLab(lab(ks(i)),lab(ks(i+1.)),f);
// Deeper toward the floor, and a soft light in the upper middle.
c.x+=.05*(q.y-.5)+.03*max(0.,1.-length((q-vec2(.5,.68))*vec2(1.1,1.5)));
return unlab(c);}
