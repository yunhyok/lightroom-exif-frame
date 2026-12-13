-- Optional manual test for an isolated catalog and one synthetic JPEG.
-- Place this script as Check.lua in work/host-test/work/ThemeCheck.lrplugin,
-- beside the built plug-in code and bin/. Use a separate test toolkit ID
-- and a single Library menu entry pointing to Check.lua.
-- Only the explicitly armed test catalog can import the synthetic fixture.
local App = import 'LrApplication'
local Binding = import 'LrBinding'
local Context = import 'LrFunctionContext'
local Files = import 'LrFileUtils'
local Paths = import 'LrPathUtils'
local Session = import 'LrExportSession'
local Tasks = import 'LrTasks'
local View = import 'LrView'
local Json = require 'Json'
local Frame = require 'Frame'
local Export = require 'Export'

local function norm(p)
    return tostring(p):lower():gsub('\\', '/'):gsub('/+$', '')
end
local root = Paths.parent(_PLUGIN.path)
local fixture = Paths.child(Paths.child(root, 'test-input'), 'fixture.jpg')
local out = Paths.child(root, 'sdk-output')
local allow = Paths.child(root, 'run-once.txt')
if not norm(_PLUGIN.path):match('/work/host%-test/work/themecheck%.lrplugin$')
    or Files.exists(allow) ~= 'file' or Files.readFile(allow) ~= 'fixture.jpg'
    or Files.exists(out) ~= 'directory' then return end

Context.postAsyncTaskWithContext('EXIF Frame isolated test', function(ctx)
    if Files.readFile(allow) ~= 'fixture.jpg' then return end
    local evidence = { results={}, status='starting' }
    local function save()
        local f = assert(io.open(Paths.child(out, 'evidence.json'), 'wb'))
        assert(f:write(Json.encode(evidence)))
        assert(f:close())
    end
    local ok, err = Tasks.pcall(function()
        save()
        local catalog = App.activeCatalog()
        local catalogFolder = Paths.child(root, 'Lightroom-Test')
        local function guard()
            local path = App.activeCatalog():getPath()
            assert(norm(Paths.parent(path)) == norm(catalogFolder), 'Refusing non-test catalog')
            assert(norm(Paths.leafName(path)):match('^lightroom%-test.*%.lrcat$'), 'Wrong catalog')
        end
        guard()
        assert(Files.exists(fixture)=='file')
        assert(Files.exists(Frame.helperPath())=='file')
        local armed = assert(io.open(allow,'wb'))
        assert(armed:write('used'))
        assert(armed:close())
        evidence.status='ui'
        save()
        local properties = Binding.makePropertyTable(ctx)
        properties.ef_outputFolder=out
        properties.LR_export_destinationType='specificFolder'
        properties.LR_export_destinationPathPrefix=out
        Export.startDialog(properties)
        local sections=Export.sectionsForBottomOfDialog(View.osFactory(), properties)
        evidence.sections=#sections
        assert(#sections==5)
        assert(not properties.LR_cantExportBecause, tostring(properties.LR_cantExportBecause))
        evidence.status='fixture'
        save()
        local photo = catalog:findPhotoByPath(fixture)
        if not photo then
            catalog:withWriteAccessDo('Import EXIF Frame test fixture',function()
                guard()
                photo=catalog:addPhoto(fixture)
            end,{timeout=10})
        end
        assert(photo and norm(photo:getRawMetadata('path'))==norm(fixture),'Unexpected photo')
        evidence.metadata=Frame.displayMetadata(photo)
        local jobdir=Frame.temporary(ctx)
        local function profileTest(profile)
            guard()
            local p={}
            Frame.applyDefaults(p)
            p.ef_outputFolder=out
            p.ef_format='png'
            p.ef_colorSpace=profile
            p.ef_focalMode='actual'
            p.LR_embeddedMetadataOption='all'
            p.LR_size_doConstrain=false
            p.LR_outputSharpeningOn=false
            p.LR_renamingTokensOn=false
            p.LR_useWatermark=false
            Frame.renderSettings(p)
            p.LR_exportServiceProvider='com.adobe.ag.export.file'
            p.LR_exportServiceProviderTitle='Hard Drive'
            p.LR_export_destinationType='specificFolder'
            p.LR_export_destinationPathPrefix=out
            p.LR_export_useSubfolder=false
            p.LR_reimportExportedPhoto=false
            p.LR_collisionHandling='rename'
            evidence.status='render ' .. profile
            save()
            local session=Session {photosToExport={photo},exportSettings=p}
            assert(Frame.isOriginal(fixture,nil,{sources=Frame.batchSources(session)}),'Original missing from batch')
            local count=0
            for _,rendition in session:renditions() do
                local rendered,path=rendition:waitForRender()
                assert(rendered, tostring(path))
                assert(norm(Paths.parent(path))==norm(out) and norm(path):match('%.tiff?$'))
                count=count+1
                local list=profile=='sRGB' and Frame.themeItems(p) or {{value='strap'}}
                for _,item in ipairs(list) do
                    guard()
                    local theme=item.value
                    evidence.status=profile .. ' ' .. theme
                    save()
                    p.ef_theme=theme
                    properties.ef_theme=theme
                    local name=profile .. '-' .. theme .. '.png'
                    local row={theme=theme,profile=profile,input=Paths.leafName(path)}
                    local success, result=Tasks.pcall(function()
                        return Frame.run(p,photo,path,jobdir,false,Paths.child(out,name),'rename')
                    end)
                    if success then
                        row.ok=result.ok
                        row.output=Paths.leafName(result.output_path)
                        row.width=result.width
                        row.height=result.height
                        row.brand=result.brand_info
                        row.warnings=result.warnings
                    else
                        row.ok=false
                        row.error=tostring(result)
                    end
                    evidence.results[#evidence.results+1]=row
                    save()
                end
            end
            assert(count==1,'Unexpected rendition count')
        end
        for _,profile in ipairs({'sRGB','AdobeRGB','ProPhotoRGB'}) do profileTest(profile) end
        for _,row in ipairs(evidence.results) do assert(row.ok,row.error) end
        assert(#evidence.results==18)
    end)
    evidence.status=ok and 'complete' or 'failed'
    if not ok then evidence.error=tostring(err) end
    save()
end)
