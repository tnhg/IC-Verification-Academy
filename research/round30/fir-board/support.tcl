# Device-database probe only. No hardware manager or project.
set_param general.maxThreads 2
puts "TOOL [version -short]"
puts "THREADS [get_param general.maxThreads]"
set dev [get_parts -quiet xc7a35tcpg236-1]
if {[llength $dev]!=1} {error "Missing Artix-7 device database"}
puts "PART $dev"
puts "FAMILY [get_property FAMILY $dev]"
puts "PACKAGE [get_property PACKAGE $dev]"
puts "SPEED [get_property SPEED $dev]"
puts "DATABASE_OK"
