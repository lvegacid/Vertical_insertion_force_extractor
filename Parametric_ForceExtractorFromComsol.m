clear;
clc;


%% For Ubuntu
% Write in Terminal:   /home/Comsol/Comsol/comsol64/multiphysics/bin/comsol mphserver
addpath('/home/Comsol/Comsol/comsol64/multiphysics/mli')
rehash
which mphstart
mphstart(2036)
mphversion
disp('LiveLink is ready')
%% Cargar el modelo y comprobar que se ha incluido el calculo ForceCalculation


import com.comsol.model.*
import com.comsol.model.util.*
disp('LiveLink is ready')

modelFile = '/home/Comsol/Simulation files/Kepler/Kepler_nonlinear_50mT_237ppm_zigzag_Vertical_Slide.mph';
model = mphload(modelFile);
% modelFile = 'Z:\Projects\Magnets\Simulations\Kepler\Assembly\Kepler_nonlinear_50mT_237ppm_zigzag_Assembly.mph';
% model = mphload(modelFile);

% Extraer la carpeta del modelo para guardar los archivos de salida
[modelPath, modelName, modelExt] = fileparts(modelFile);
outputDir = modelPath;

Fx = mphglobal(model,'comp1.mfnc.Forcex_32');

% alphaData = importdata('C:\Users\Lucas\Documents\MATLAB\anillo7.txt');
%% Cargar el archivo .txt para obtener vectores de magnetizacion y  tamaño del cubo asociados en el .txt final

% IMPORTANT: Verify and update the file path if necessary
alphaDataFile = '/mnt/mrilab/Projects/Kepler/Halbach/50mT_237ppm_zigzag_HalfCubeAlternated/fullbody_50mT_237ppmsFlat_434Linear_zigzag.txt';
alphaData = importdata(alphaDataFile);
%alphaData = importdata('Z:\Projects\Kepler\Halbach\50mT_237ppm_zigzag_HalfCubeAlternated\fullbody_50mT_237ppmsFlat_434Linear_zigzag.txt');

%alphaData = importdata('C:\Users\RF_user\Desktop\Preclínico\preclinico_1layer_142mT_74ppms.txt');


% File: cubeCenterPosX | cubeCenterPosY | cubeCenterPosZ | Br |normalisedMagnX | normalisedMagnY | normalisedMagnZ | cubeSizeX | cubeSizeY | cubeSizeZ
cubeCenterPos(:,1) = alphaData(:,1);
cubeCenterPos(:,2) = alphaData(:,2);
cubeCenterPos(:,3) = alphaData(:,3);

Br_all      = alphaData(:,4);
MagDir_all  = alphaData(:,5:7);
CubeSize_all = alphaData(:,8:10);

%% Extraer numero total de imanes (esto se puede saltar si ya se sabe el numero de imanes. )

geom = model.component('comp1').geom('geom1');

% Lista de todas las features de la geometría

featTags = string(geom.feature().tags);

% Quedarnos solo con las que empiezan por 'blk'. Cuenta el numero de bloques, si para universo se ha incluido geometria de bloque en vez de esfera/cilindro, tenerlo en cuenta
blkTags = featTags(startsWith(featTags,'blk'));

Nmagnets = numel(blkTags);

disp(['Numero total de bloques: ' num2str(Nmagnets)]);
%% To see which is the solution activated
disp('---- DATASETS DISPONIBLES ----')
d = cell(model.result().dataset().tags);
for i = 1:numel(d)
    sol = char(model.result().dataset(d{i}).getString('solution'));
    fprintf('[%d] %s  |  %s  |  sol: %s\n', ...
        i, d{i}, char(model.result().dataset(d{i}).label), sol);
end

%% To see all available solutions
disp('---- SOLUCIONES DISPONIBLES ----')
s = cell(model.sol().tags);
for i = 1:numel(s)
    fprintf('[%d] %s  |  %s\n', ...
        i, s{i}, char(model.sol(s{i}).label()));
end

%% Selección por dataset y soluciones dentro del dataset
selected_dataset = 'dset6';   % Cambia por el dataset que quieras usar
selected_solutions = 3:18;   % Índices de soluciones a procesar

test_only_header = true;  % Cambia a false para ejecutar el procesamiento completo

% Validar dataset
disp('---- DATASETS DISPONIBLES ----')
for i = 1:numel(d)
    fprintf('[%d] %s\n', i, d{i});
end
if ~any(strcmp(selected_dataset, d))
    error('Dataset %s no existe. Usa uno de los datasets listados arriba.', selected_dataset);
end

disp(['Dataset seleccionado: ' selected_dataset]);

if test_only_header
    filename = fullfile(outputDir, [modelName '_' selected_dataset '_header_test.txt']);
    fileID = fopen(filename,'w');
    fprintf(fileID, 'Magnet number\t');
    fprintf(fileID, 'Fx\tFy\tFz\t');
    fprintf(fileID, 'Tx\tTy\tTz\t');
    fclose(fileID);
    disp(['Archivo de prueba guardado: ' filename]);
    return;
end

disp(['Dataset seleccionado: ' selected_dataset]);

% Validar soluciones
disp('---- SOLUCIONES DISPONIBLES ----')
s = cell(model.sol().tags);
for i = 1:numel(s)
    fprintf('[%d] %s  |  %s\n', i, s{i}, char(model.sol(s{i}).label()));
end
if any(selected_solutions < 1) || any(selected_solutions > numel(s))
    error('selected_solutions contiene índices fuera de rango. Usa valores entre 1 y %d.', numel(s));
end

%% DETECT ACTIVE BLOCKS IN DATASET (blocks with defined forces)
fprintf('\n=== DETECTANDO BLOQUES ACTIVOS EN DATASET ===\n');
disp(['Dataset seleccionado: ' selected_dataset]);

blkTags = featTags(startsWith(featTags,'blk'));
blkIds = str2double(erase(blkTags,'blk'));

% Detect which blocks are actually active (have forces defined)
active_indices = [];
active_blkTags = [];
active_blkIds = [];

for idx = 1:numel(blkTags)
    blkId = blkIds(idx);
    try
        % Try to get a force value to check if block is active
        test_val = mphglobal(model, ['comp1.mfnc.Forcex_' num2str(blkId)], 'dataset', selected_dataset);
        if ~isnan(test_val)
            active_indices = [active_indices, idx];
            active_blkTags = [active_blkTags, blkTags(idx)];
            active_blkIds = [active_blkIds, blkId];
        end
    catch
        % Block not available in this dataset - skip
    end
end

Nmagnets_active = numel(active_indices);
fprintf('Total de bloques en geometría: %d\n', numel(blkTags));
fprintf('Bloques ACTIVOS en dataset %s: %d\n', selected_dataset, Nmagnets_active);
fprintf('Bloques activos: ');
fprintf('%d ', active_blkIds);
fprintf('\n\n');

% Validar que hay magnetes activos
if Nmagnets_active == 0
    error('No hay bloques activos en el dataset %s', selected_dataset);
end

% Read sweep parameters if they exist
fprintf('=== DETECTANDO PARÁMETROS DE BARRIDO ===\n');
% Try to get parametric values
parametric_vars = {};
try
    params = model.param().names();
    for i = 1:numel(params)
        try
            pval = mphglobal(model, params{i}, 'dataset', selected_dataset);
            parametric_vars{end+1} = params{i};
            fprintf('Parámetro: %s = %g\n', params{i}, pval);
        catch
        end
    end
end
if isempty(parametric_vars)
    disp('  (No parametric sweep detected)');
end
fprintf('\n');

% Bucle sobre las soluciones seleccionadas dentro del dataset
for sol_idx = selected_solutions
    sol_tag = s{sol_idx};
    label = char(model.sol(sol_tag).label());
    safeLabel = regexprep(label,'[^A-Za-z0-9_]','_');
    
    % Create subfolder for this parametric step
    stepFolderPath = fullfile(outputDir, safeLabel);
    if ~exist(stepFolderPath, 'dir')
        mkdir(stepFolderPath);
    end
    
    filename = fullfile(stepFolderPath, [modelName '_' selected_dataset '_' sol_tag '_' safeLabel '.txt']);

    % Ajustar solución dentro del dataset seleccionado
    model.result.dataset(selected_dataset).set('solution', sol_tag);

    % Verificar la selección
    if Nmagnets_active > 0
        test_blk = active_blkIds(1);
        Fx_check = mphglobal(model, ['comp1.mfnc.Forcex_' num2str(test_blk)], 'dataset', selected_dataset);
        disp(['Procesando dataset ' selected_dataset ' con solución ' sol_tag ' -> Fx_' num2str(test_blk) ' = ' num2str(Fx_check)]);
    end

    fileID = fopen(filename,'w');
    fprintf(fileID, 'Magnet number\t');
    fprintf(fileID, 'Fx\tFy\tFz\t');
    fprintf(fileID, 'Tx\tTy\tTz\t');
    fprintf(fileID, 'PosX\tPosY\tPosZ\t');
    fprintf(fileID, 'Br\t');
    fprintf(fileID, 'Mx\tMy\tMz\t');
    fprintf(fileID, 'SizeX\tSizeY\tSizeZ\n');

    % Export only ACTIVE blocks
    for active_idx = 1:Nmagnets_active
        geom_idx = active_indices(active_idx);
        blkTag = active_blkTags(active_idx);
        idxBlk = active_blkIds(active_idx);
        
        % Match active block to alphaData
        % Use block ID as index into alphaData
        data_idx = idxBlk;
        if data_idx > size(alphaData, 1)
            warning('Block blk%d (index %d) exceeds alphaData size (%d). Skipping.', idxBlk, data_idx, size(alphaData, 1));
            continue;
        end
        
        cubeFeature = model.component('comp1').geom('geom1').feature(blkTag);
        position = cubeFeature.getString('pos');
        % Ensure position is a string
        if iscell(position)
            position = position{1};
        end
        position_str = char(position);
        % Parse and evaluate the position components
        posParts = strsplit(position_str, ',');
        Lpos = zeros(1, 3);
        pos_labels = {'X', 'Y', 'Z'};
        for p = 1:3
            expr = strtrim(posParts{p});
            try
                Lpos(p) = mphglobal(model, expr, 'dataset', selected_dataset);
            catch
                warning('Could not evaluate position[%d] = "%s" for block %s', p, expr, blkTag);
                Lpos(p) = NaN;
            end
        end
        if any(isnan(Lpos))
            warning('NaN detected in position for %s. Expr: %s', blkTag, position_str);
        end

        try
            Fx = mphglobal(model, ['comp1.mfnc.Forcex_' num2str(idxBlk)], 'dataset', selected_dataset);
            Fy = mphglobal(model, ['comp1.mfnc.Forcey_' num2str(idxBlk)], 'dataset', selected_dataset);
            Fz = mphglobal(model, ['comp1.mfnc.Forcez_' num2str(idxBlk)], 'dataset', selected_dataset);

            Tx = mphglobal(model, ['comp1.mfnc.Tx_' num2str(idxBlk)], 'dataset', selected_dataset);
            Ty = mphglobal(model, ['comp1.mfnc.Ty_' num2str(idxBlk)], 'dataset', selected_dataset);
            Tz = mphglobal(model, ['comp1.mfnc.Tz_' num2str(idxBlk)], 'dataset', selected_dataset);
        catch err
            warning('Could not extract forces for blk%d: %s', idxBlk, err.message);
            Fx = NaN; Fy = NaN; Fz = NaN;
            Tx = NaN; Ty = NaN; Tz = NaN;
        end

        posX = Lpos(1);
        posY = Lpos(2);
        posZ = Lpos(3);

        Br   = Br_all(data_idx);
        Mx0  = MagDir_all(data_idx,1);
        My0  = MagDir_all(data_idx,2);
        Mz0  = MagDir_all(data_idx,3);
        SizeX = CubeSize_all(data_idx,1);
        SizeY = CubeSize_all(data_idx,2);
        SizeZ = CubeSize_all(data_idx,3);

        fprintf(fileID, '%d\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\t%g\n', ...
            idxBlk, Fx, Fy, Fz, Tx, Ty, Tz, posX, posY, posZ, Br, Mx0, My0, Mz0, SizeX, SizeY, SizeZ);
    end

    fclose(fileID);
    fprintf('Archivo guardado: %s (%d imanes activos exportados)\n', filename, Nmagnets_active);
end

%% PLOT - Read exported .txt and generate visualization
fprintf('\n=== PLOTTING SECTION ===\n');
fprintf('Select a .txt file to plot (or press Ctrl+C to skip)\n');

% Select .txt file to plot
[txt_file, txt_path] = uigetfile('*.txt', 'Select .txt file to plot', outputDir);
if isequal(txt_file, 0)
    disp('No file selected. Skipping plot.');
else
    plot_txt_path = fullfile(txt_path, txt_file);
    disp(['Reading: ' plot_txt_path]);
    
    % Read the .txt file with 'preserve' naming to keep original column headers
    opts = detectImportOptions(plot_txt_path, 'FileType', 'text', 'Delimiter', '\t');
    opts.VariableNamingRule = 'preserve';
    plot_data = readtable(plot_txt_path, opts);
    
    % Extract columns (use original header names with spaces)
    magnet_number = plot_data.("Magnet number");
    Fx = plot_data.Fx;
    Fy = plot_data.Fy;
    Fz = plot_data.Fz;
    Tx = plot_data.Tx;
    Ty = plot_data.Ty;
    Tz = plot_data.Tz;
    posX = plot_data.PosX;
    posY = plot_data.PosY;
    posZ = plot_data.PosZ;
    
    % Calculate magnitudes
    F_mag = sqrt(Fx.^2 + Fy.^2 + Fz.^2);
    T_mag = sqrt(Tx.^2 + Ty.^2 + Tz.^2);
    
    % Calculate global limits for all components
    x_lim = [min(posX), max(posX)];
    y_lim = [min(posY), max(posY)];
    z_lim = [min(posZ), max(posZ)];
    
    % Define components to plot
    components = {
        struct('name', 'Fx', 'data', Fx, 'type', 'force'),
        struct('name', 'Fy', 'data', Fy, 'type', 'force'),
        struct('name', 'Fz', 'data', Fz, 'type', 'force'),
        struct('name', 'F_mag', 'data', F_mag, 'type', 'force_magnitude'),
        struct('name', 'Tx', 'data', Tx, 'type', 'torque'),
        struct('name', 'Ty', 'data', Ty, 'type', 'torque'),
        struct('name', 'Tz', 'data', Tz, 'type', 'torque'),
        struct('name', 'T_mag', 'data', T_mag, 'type', 'torque_magnitude')
    };
    
    % Loop over components and create plots
    for comp_idx = 1:numel(components)
        comp = components{comp_idx};
        comp_name = comp.name;
        comp_data = comp.data;
        comp_type = comp.type;
        
        % Determine colormap and limits
        if contains(comp_type, 'magnitude')
            vmin = 0;
            vmax = max(comp_data);
            cmap_name = 'hot';
        else
            vmax = max(abs(comp_data));
            vmin = -vmax;
            cmap_name = 'seismic';
        end
        
        % Skip if all zeros
        if vmax == 0
            vmax = 1;
        end
        
        % Create colormap
        cmap = colormap(cmap_name);
        
        % Find min/max indices
        [~, imax] = max(comp_data);
        [~, imin] = min(comp_data);
        
        % Create figure with subplots
        fig = figure('Name', sprintf('Force_%s', comp_name), 'NumberTitle', 'off');
        fig.Position = [100, 100, 1600, 400];
        
        % Create tile layout similar to Python version
        % 3D plot, XY, XZ, YZ, colorbar
        tiledlayout(1, 5, 'TileSpacing', 'compact', 'Padding', 'compact');
        
        % 3D Scatter plot
        ax3d = nexttile;
        scatter3(posX, posY, posZ, 40, comp_data, 'filled', 'CDataSource', 'comp_data');
        hold on;
        scatter3(posX(imax), posY(imax), posZ(imax), 180, '^', ...
            'MarkerFaceColor', [0.6 0 0], 'MarkerEdgeColor', 'black', 'LineWidth', 1.5);
        scatter3(posX(imin), posY(imin), posZ(imin), 180, 'v', ...
            'MarkerFaceColor', [0 0 0.6], 'MarkerEdgeColor', 'black', 'LineWidth', 1.5);
        hold off;
        colormap(ax3d, cmap);
        caxis([vmin, vmax]);
        axis equal;
        xlim(x_lim);
        ylim(y_lim);
        zlim(z_lim);
        xlabel('x [m]');
        ylabel('y [m]');
        zlabel('z [m]');
        grid on;
        view(45,30);
        
        % XY projection
        ax = nexttile;
        scatter(posX, posY, 40, comp_data, 'filled');
        hold on;
        scatter(posX(imax), posY(imax), 130, '^', ...
            'MarkerFaceColor', [0.6 0 0], 'MarkerEdgeColor', 'black');
        scatter(posX(imin), posY(imin), 130, 'v', ...
            'MarkerFaceColor', [0 0 0.6], 'MarkerEdgeColor', 'black');
        hold off;
        colormap(ax, cmap);
        caxis([vmin, vmax]);
        axis equal;
        xlim(x_lim);
        ylim(y_lim);
        xlabel('x [m]');
        ylabel('y [m]');
        grid on;
        
        % XZ projection
        ax = nexttile;
        scatter(posX, posZ, 40, comp_data, 'filled');
        hold on;
        scatter(posX(imax), posZ(imax), 130, '^', ...
            'MarkerFaceColor', [0.6 0 0], 'MarkerEdgeColor', 'black');
        scatter(posX(imin), posZ(imin), 130, 'v', ...
            'MarkerFaceColor', [0 0 0.6], 'MarkerEdgeColor', 'black');
        hold off;
        colormap(ax, cmap);
        caxis([vmin, vmax]);
        axis equal;
        xlim(x_lim);
        zlim(z_lim);
        xlabel('x [m]');
        ylabel('z [m]');
        grid on;
        
        % YZ projection
        ax = nexttile;
        scatter(posY, posZ, 40, comp_data, 'filled');
        hold on;
        scatter(posY(imax), posZ(imax), 130, '^', ...
            'MarkerFaceColor', [0.6 0 0], 'MarkerEdgeColor', 'black');
        scatter(posY(imin), posZ(imin), 130, 'v', ...
            'MarkerFaceColor', [0 0 0.6], 'MarkerEdgeColor', 'black');
        hold off;
        colormap(ax, cmap);
        caxis([vmin, vmax]);
        axis equal;
        xlim(y_lim);
        ylim(z_lim);
        xlabel('y [m]');
        ylabel('z [m]');
        grid on;
        
        % Colorbar
        ax_cb = nexttile;
        colormap(ax_cb, cmap);
        cb = colorbar(ax_cb, 'Limits', [vmin, vmax]);
        cb.Label.String = sprintf('%s', comp_name);
        axis(ax_cb, 'off');
        
        % Title
        sgtitle(sprintf('%s - MAX: %.3f (M%d), MIN: %.3f (M%d)', ...
            comp_name, comp_data(imax), magnet_number(imax), ...
            comp_data(imin), magnet_number(imin)), 'FontSize', 12);
        
        % Save figure
        [file_base, ~] = strtok(txt_file, '.');
        output_fig = fullfile(txt_path, sprintf('%s_%s.png', file_base, comp_name));
        exportgraphics(fig, output_fig, 'Resolution', 300);
        fprintf('  Saved: %s\n', output_fig);
        close(fig);
    end
    
    fprintf('Plotting complete!\n');
end