// Regenerate with lucide@1.96.0 installed in .work
const {icons}=require("../.work/node_modules/lucide");
const names="LayoutDashboard Route Blocks SquareActivity BookOpen BookMarked Library NotebookPen GraduationCap BriefcaseBusiness Search Moon Sun Menu X ChevronRight ChevronLeft ArrowRight ArrowLeft ArrowUpRight ArrowDown ChevronDown Check CheckCheck CircleCheck CheckCircle2 Clock Clock3 Circle CircleHelp CirclePlay CircleDot Play Pause RotateCcw RotateCw SkipForward Cpu Terminal SquareTerminal SquareCode Braces CodeXml CodeXml Database Component Network Workflow Binary Activity Radio Cable Bug FlaskConical Radar Boxes BookOpenCheck BookText Files FileCode CornerDownLeft SlidersHorizontal CalendarDays ChartNoAxesColumn ChartPie Download Upload Trash2 Bookmark BookmarkCheck BookCopy ExternalLink Copy ClipboardCheck Lightbulb ListChecks ListTree Map Layers Layers3 Hash PanelLeftClose PanelLeftOpen Eye EyeOff ScrollText FileText Info Pencil PenLine CircleAlert FolderGit2 Plug Zap BadgeCheck FileCheck2 Send WandSparkles BookType Monitor Cog Settings Crosshair Target Expand Maximize2 Minimize2 Microscope ArrowUpDown LineChart Waypoints FolderOpen BadgeInfo Sparkles".split(" ");
let result={};
for(let name of names){
  if(!icons[name]) {console.log(name);continue}
  result[name]=icons[name].map(([type,attrs])=>'<'+type+' '+Object.entries(attrs).map(([k,v])=>k+'="'+v+'"').join(' ')+'/>').join('')
}
require('fs').writeFileSync('web/icons.js','// Lucide 1.96.0 • see lucide-LICENSE.txt\nexport default '+JSON.stringify(result,null,1)+'\n')
