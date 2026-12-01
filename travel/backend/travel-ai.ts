const origin="https://lstefanini1990-gif.github.io";
const headers={"Access-Control-Allow-Origin":origin,"Access-Control-Allow-Headers":"authorization,apikey,content-type,x-client-info","Access-Control-Allow-Methods":"POST, OPTIONS","Content-Type":"application/json","Cache-Control":"no-store","Vary":"Origin"};
const reply=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers});
const sensitive=(s:string)=>/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]){10,30}\b|(?:\d[ -]?){13,19}|\b(?:password|passaporto|passport|pin|booking reference|codice prenotazione|api.?key|refresh.?token|access.?token|cvv)\b/i.test(s);
Deno.serve(async(req:Request)=>{
 if(req.method==="OPTIONS")return new Response(null,{status:204,headers});
 if(req.method!=="POST")return reply({error:"Method not allowed"},405);
 if(req.headers.get("origin")&&req.headers.get("origin")!==origin)return reply({error:"Origin not allowed"},403);
 try{
 const auth=req.headers.get("authorization")||"";
 if(!/^Bearer [^\s]+$/.test(auth))return reply({error:"Sign in first"},401);
 const base=Deno.env.get("SUPABASE_URL"),anon=Deno.env.get("SUPABASE_ANON_KEY"),service=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
 if(!base||!anon||!service)return reply({error:"Server configuration unavailable"},503);
 const who=await fetch(base+"/auth/v1/user",{headers:{apikey:anon,Authorization:auth},signal:AbortSignal.timeout(8000)});
 if(!who.ok)return reply({error:"Sign in again"},401);
 const user=await who.json();
 if(typeof user.id!=="string")return reply({error:"Sign in again"},401);
 const member=await fetch(base+"/rest/v1/japan_trip_members?select=trip_id&limit=1",{headers:{apikey:anon,Authorization:auth},signal:AbortSignal.timeout(8000)});
 if(!member.ok||!(await member.json()).length)return reply({error:"AI access not authorized"},403);
 const raw=await req.text();if(raw.length>4500)return reply({error:"Request too long"},413);
 let body;try{body=JSON.parse(raw)}catch{return reply({error:"Invalid request"},400)}
 if(!body||typeof body.prompt!=="string"||body.prompt.trim().length<2||body.prompt.length>1500||!["en","it"].includes(body.language)||typeof body.currency!=="string"||!/^[A-Z]{3}$/.test(body.currency)||Object.keys(body).some(k=>!["prompt","language","currency"].includes(k)))return reply({error:"Invalid request"},400);
 if(sensitive(body.prompt))return reply({error:"Remove possible personal information or credentials before sending"},400);
 const groq=Deno.env.get("GROQ_API_KEY");if(!groq)return reply({error:"AI_NOT_CONFIGURED"},503);
 const quota=await fetch(base+"/rest/v1/rpc/travel_v4_ai_reserve",{method:"POST",headers:{apikey:service,Authorization:"Bearer "+service,"Content-Type":"application/json"},body:JSON.stringify({p_user:user.id}),signal:AbortSignal.timeout(8000)});
 if(!quota.ok)return reply({error:"Quota service unavailable"},503);
 if(await quota.json()!==true)return reply({error:"Daily AI limit reached (30 shared requests, UTC)"},429);
 const system="You are a travel planning assistant. Answer in the requested language. You have no database access or live web search. Never claim actual availability, booking or current prices. Respond only as JSON with keys answer (string) and proposals (array, max 8). For a new estimated cost use {type:'cost',title,category,currency,estimate} with category one of flights,accommodation,transport,food,activities,shopping,insurance,documents,other. Use only explicit amounts or clearly labeled illustrative estimates. For new itinerary entries use {type:'record',title,kind,date,time,duration_minutes,location,notes}, kind one of activity,accommodation,restaurant,transport,reservation,shopping,preparation,experience,guide,food; date/time may be null; never assume dates. Proposals are drafts, not bookings. No update, delete, payment or confirmed status proposals. Do not invent exchange rates. For requests to modify existing records, explain that the user should edit manually. Do not solicit personal information. No markdown or HTML.";
 const upstream=await fetch("https://api.groq.com/openai/v1/chat/completions",{method:"POST",headers:{Authorization:"Bearer "+groq,"Content-Type":"application/json"},body:JSON.stringify({model:"openai/gpt-oss-20b",messages:[{role:"system",content:system},{role:"user",content:JSON.stringify({prompt:body.prompt,language:body.language,currency:body.currency})}],response_format:{type:"json_object"},reasoning_effort:"low",max_completion_tokens:1600,temperature:0.2}),signal:AbortSignal.timeout(25000)});
 if(!upstream.ok)return reply({error:upstream.status===429?"AI provider limit reached":"AI provider unavailable"},upstream.status===429?429:502);
 const data=await upstream.json();let parsed;try{parsed=JSON.parse(data.choices[0].message.content)}catch{return reply({error:"Invalid AI response; try a shorter request"},502)}
 if(typeof parsed.answer!=="string")return reply({error:"Invalid AI response"},502);
 const str=(v:unknown,n:number)=>typeof v==="string"?v.trim().slice(0,n):"";
 const proposals=[];
 for(const p of (Array.isArray(parsed.proposals)?parsed.proposals.slice(0,8):[])){
 if(!p||typeof p!=="object")continue;
 const title=str(p.title,250);if(!title)continue;
 if(p.type==="cost"&&["flights","accommodation","transport","food","activities","shopping","insurance","documents","other"].includes(p.category)&&typeof p.estimate==="number"&&Number.isFinite(p.estimate)&&p.estimate>=0&&p.estimate<1e10&&typeof p.currency==="string"&&/^[A-Z]{3}$/.test(p.currency))proposals.push({type:"cost",title,category:p.category,currency:p.currency,estimate:Math.round(p.estimate*100)/100});
 if(p.type==="record"&&["activity","accommodation","restaurant","transport","reservation","shopping","preparation","experience","guide","food"].includes(p.kind))proposals.push({type:"record",title,kind:p.kind,date:typeof p.date==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(p.date)?p.date:null,time:typeof p.time==="string"&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(p.time)?p.time:null,duration_minutes:Number.isInteger(p.duration_minutes)&&p.duration_minutes>=0&&p.duration_minutes<=10080?p.duration_minutes:null,location:str(p.location,250),notes:str(p.notes,1500)});
 }
 return reply({answer:parsed.answer.slice(0,5000),proposals});
 }catch{return reply({error:"AI request unavailable; no changes made"},503)}
});