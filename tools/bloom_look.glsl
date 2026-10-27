// The Bloom look: a soft object filled with wide bands of strong colour.
// Measured on 2026-10-26 from two frames of "Eternal Bloom" (teknosis_sis,
// made in Cinema 4D). Every pixel of those frames is one saturated colour
// times a soft light, plus a pale lavender on the parts that face up, in
// linear light: colour = band * lamp + lavender * sky. Over 140,000 pixels
// that rule misses by about a third of the smallest step an eye can see.
// So:
//  1. The colour belongs to the object. It runs along each part in wide
//     bands, and the bands move. Light never picks the colour.
//  2. Light only makes a colour brighter or dimmer (lamp 0.3 to 0.95). A
//     shadow is the same colour, a little darker: no navy shadow, no rim,
//     no shine. Tops that face up go paler, toward lavender.
//  3. Neighbouring bands meet through cream or navy, so no two colours
//     mix to mud.
//  4. The edge is sharp, and the ground is one flat pale lavender.
float map(vec3 p);
float bss(float a,float b,float x){float k=clamp((x-a)/(b-a),0.,1.);return k*k*(3.-2.*k);}
// The six band colours in linear light, as the reel shows them at full lamp.
const vec3 BLOOM_BLUE=vec3(.053,.165,1.);    // #4171ff
const vec3 BLOOM_CREAM=vec3(1.,.888,.578);   // #fff2c8
const vec3 BLOOM_GREEN=vec3(.247,.48,.002);  // #88b808
const vec3 BLOOM_PINK=vec3(1.,.6,.74);       // #ffcbdf
const vec3 BLOOM_RED=vec3(.8,.034,.082);     // #e73451
const vec3 BLOOM_NAVY=vec3(.001,.013,.08);   // #041f50
const vec3 BLOOM_LAV=vec3(.776,.738,1.);     // #e4dfff, the light from above
const vec3 BLOOM_BG=vec3(.863,.886,.941);    // #dce2f0, already as the screen shows it
// The colour run. x is a place along a part; the run repeats every 1.
vec3 bloomBand(float x){x=fract(x);
if(x<.155)return mix(BLOOM_BLUE,BLOOM_CREAM,bss(.09,.155,x));
if(x<.25)return mix(BLOOM_CREAM,BLOOM_GREEN,bss(.2,.25,x));
if(x<.41)return mix(BLOOM_GREEN,BLOOM_PINK,bss(.34,.41,x));
if(x<.58)return mix(BLOOM_PINK,BLOOM_RED,bss(.46,.58,x));
if(x<.79)return mix(BLOOM_RED,BLOOM_NAVY,bss(.75,.79,x));
return mix(BLOOM_NAVY,BLOOM_BLUE,bss(.79,.85,x));}
// Light a band colour at point p with normal n. One big soft lamp in
// front, up and to the right, wraps all the way round; a crease gets a
// little less; a top that faces the sky gets the lavender laid on.
vec3 bloomLight(vec3 band,vec3 p,vec3 n){
float k=dot(n,normalize(vec3(.35,.55,.75)))*.5+.5;
float ao=clamp(map(p+n*.1)/.1,0.,1.);
float lamp=(.3+.65*pow(k,1.5))*(.75+.25*ao);
float sky=.42*bss(.25,.95,n.y)*ao;
return band*lamp+BLOOM_LAV*sky;}
// Linear light to the screen.
vec3 bloomScreen(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}

// The ten colour loop (version 2, 2026-10-26). A loop rendered our own
// flower again and again, scored each picture against a screen recording
// of the reel and kept every gain: it scored 90.3, and the recording
// scored against itself scores 96.8. Chris then tuned it by eye: more of
// the dark colours, an even blend with no lines, a softer edge, a little
// shadow. The rule:
//  1. Ten colours in a loop (blue, periwinkle, cream, green, pink, pink red,
//     red, wine, near black, navy), each flowing evenly into the next.
//  2. A shape says where a point is in the loop: up a stem, then outward
//     from a flower's centre line. The loop slides over time, so a colour
//     climbs the stem and opens out to the petal tips.
//  3. A surface turned away from you moves a little further along the loop.
//     A soft lamp from the upper right and darker creases give a little
//     shadow, and a top that faces up gets a little lavender.
// The colours in linear light, on the brightness of his screenshots.
vec3 bloomStop(int i){
if(i==0)return vec3(.057,.098,.908);   // blue #4458f4
if(i==1)return vec3(.225,.315,1.);   // periwinkle #8298ff
if(i==2)return vec3(.732,.736,.475);   // cream #dedfb7
if(i==3)return vec3(.157,.443,.059);   // green #6eb245
if(i==4)return vec3(1.,.315,.597);   // pink #ff98cb
if(i==5)return vec3(1.,.098,.248);   // pink red #ff5888
if(i==6)return vec3(.775,.003,.063);   // red #e40b47
if(i==7)return vec3(.238,.012,.049);   // wine #861c3e
if(i==8)return vec3(.016,.015,.05);   // near black #22213f
return vec3(.028,.05,.338);}           // navy #2e3f9d
// How much of the loop each colour takes (they add up to 1). The dark
// four (red, wine, near black, navy) take about half.
float bloomWidth(int i){if(i==0)return 0.1088;if(i==1)return 0.0425;if(i==2)return 0.1154;if(i==3)return 0.1767;if(i==4)return 0.0203;if(i==5)return 0.0626;if(i==6)return 0.0921;if(i==7)return 0.0720;if(i==8)return 0.1561;return 0.1536;}
vec3 bloomRamp(float x){x=fract(x);float a=0.;
for(int i=0;i<10;i++){float w=bloomWidth(i);if(x<a+w||i==9){int j=i+1;if(j>9)j=0;
float k=clamp((x-a)/w,0.,1.);
return mix(bloomStop(i),bloomStop(j),mix(bss(0.,1.,k),k,.35));}a+=w;}
return bloomStop(0);}
// The colour of a point with no shadow: x is its place in the loop, n its
// normal, rd the ray.
vec3 bloomColour(float x,vec3 n,vec3 rd){
float f=clamp(dot(n,-rd),0.,1.);
vec3 c=bloomRamp(x+.172*pow(1.-f,1.1));
return c+BLOOM_LAV*.276*bss(.25,.95,n.y);}
// The same with the little shadow: a soft lamp, and creases a shade darker.
// ao says how open the surface is: 1 out in the open, 0 deep in a crease.
// Any shape can wear the look through this: a shape made of triangles (a
// mesh, like the knots in tools/knots.js) works its ao out once, and a
// shape found by marching rays uses bloomShade below.
vec3 bloomTone(float x,vec3 n,vec3 rd,float ao){
float f=clamp(dot(n,-rd),0.,1.);
vec3 c=bloomRamp(x+.172*pow(1.-f,1.1));
float k=dot(n,normalize(vec3(.35,.55,.75)))*.5+.5;
c*=(.7525+.2475*k)*(.5125+.4875*ao);
return c+BLOOM_LAV*.276*bss(.25,.95,n.y);}
// bloomTone for a shape found by marching rays: the crease is how close
// the shape is just off the surface at p.
vec3 bloomShade(float x,vec3 p,vec3 n,vec3 rd){return bloomTone(x,n,rd,clamp(map(p+n*.06)/.06,0.,1.));}
// The loop's scale, for a shape to copy: 1.1 of the loop per unit outward
// from a flower's centre line, .194 per unit for a sweep across, .212 per
// unit up a stem. The loop slides .1 a second.
const float BLOOM_OUT=1.1,BLOOM_ACROSS=.194,BLOOM_STEM=.212,BLOOM_SPEED=.1;
