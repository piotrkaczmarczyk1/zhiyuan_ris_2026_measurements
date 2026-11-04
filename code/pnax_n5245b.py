import os
import sys
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import time
from datetime import datetime

import pyvisa as visa 

class pnax_n5245b():                                                        #
    '''                                                                     #
    VNA PNA5245 full-custom driver                                          #
    Copyright:  Pingda Guan, Dennis Andrade-Miceli                          #
                Created: Unknown                                            #
                Last update/review: 2026-03                                 #
    '''                                                                     #
    def __init__(self, address = 0):                                        #
        rm = visa.ResourceManager()                                         #
        instr = rm.open_resource(address)                                   #
        rsp = instr.query('*IDN?')                                          #
        print('Instrument IDN: %s' % rsp)                                   #
                                                                            #
        self.instr = instr                                                  #
        self.run = 0                                                        #
                                                                            #
    # --------------------------------------------------------------------- #
    # GENERATE A TIMESTAMP                                                  #
    # --------------------------------------------------------------------- #
    def getTimestamp(self):                                                 #
        '''                                                                 #
        getTimestamp                                                        #
        Copyright:  Dennis Andrade-Miceli                                   #
                    dennis.andrademiceli1@ucd.ie                            #
                    Created: 2019                                           #
                    Last update/review: 2026-03-16                          #
                                                                            #
        Generate a timestamp for internal use. The output string is used in #
        file naming to avoid overwrite measured results.                    #
                                                                            #
        Examples                                                            #
        --------                                                            #
        <instr>.getTimestamp()                                              #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        None                                                                #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        now: str                                                            #
            Timestamp in the format: YYMMDDHHMMSS.                          #
                                                                            #
        '''                                                                 #
        now = datetime.now()                                                #
        now = now.strftime('%y%m%d%H%M%S')                                  #
                                                                            #
        return now                                                          #
                                                                            #
    # --------------------------------------------------------------------- #
    # GET IDN                                                               #
    # --------------------------------------------------------------------- #
    def getIDN(self):                                                       #
        '''                                                                 #
        getIDN                                                              #
        Copyright:  Dennis Andrade-Miceli                                   #
                    dennis.andrademiceli1@ucd.ie                            #
                    Created: 2026-03-10                                     #
                    Last update/review: 2026-03-15                          #
                                                                            #
        Get the IDN from the instrument and print it on the terminal.       #
                                                                            #
        Example                                                             #
        -------                                                             #
        <instr>.getIDN()                                                    #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        None                                                                #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Display/print the instrument IDN information on the terminal.       #
                                                                            #
        '''                                                                 #
                                                                            #
        rsp = self.instr.query('*IDN?')                                     #
        print('Instrument IDN: %s' % rsp)                                   #
                                                                            #
    # --------------------------------------------------------------------- #
    # RESET                                                                 #
    # --------------------------------------------------------------------- #
    def reset(self):                                                        #
        '''                                                                 #
        reset                                                               #
        Copyright:  Dennis Andrade-Miceli                                   #
                    dennis.andrademiceli1@ucd.ie                            #
                    Created 2023/09/25                                      #
                    Last update/review 2026/03/05                           #
                                                                            #
        Simple reset function. Resets the instrument to factory settings.   #
                                                                            #
        Examples                                                            #
        --------                                                            #
        <instr>.reset()                                                     #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        None                                                                #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Resets the instrument. Check the manual for more details on the     #
        factory settings the instrument returns to after the reset.         #
        '''                                                                 #
        self.instr.write('*RST')                                            #
                                                                            #
    # --------------------------------------------------------------------- #
    # TURN OUTPUT ON/OFF                                                    #
    # --------------------------------------------------------------------- #
    def setOutState(self, state=1):                                         #
        '''                                                                 #
        setOutState                                                         #
        Copyright:  Dennis Andrade-Miceli                                   #
                    dennis.andrademiceli1@ucd.ie                            #
                    Create: Unknown                                         #
                    Laste update/review: 2026-0315                          #
                                                                            #
        Set the RF output status of the instrument, i.e., turns it ON or OFF#
        By default (function without arguments) turn it ON.                 #
                                                                            #
        Examples                                                            #
        --------                                                            #
        Turn the instrument ON:                                             #
            <instr>.setState()                                              #
            <instr>.setState(state=1)                                       #
        Turn the instrument OFF:                                            #
            <instr>.setState(0)                                             #
            <instr>.setState(state=0)                                       #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        state: int                                                          #
            Turn the output ON/OFF                                          #
            Options: 1 (ON), 0 (OFF)                                        #
            Default value: 1 (ON)                                           #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Turn the instrument output on.                                      #
                                                                            #
        '''                                                                 #
        self.instr.write(':output:state %d' % (state))                      #
                                                                            #
    # --------------------------------------------------------------------- #
    # CLEAR PREVIOUS MEASUREMENTS STORED AND DISPLAYED                      #
    # --------------------------------------------------------------------- #
    def clearMeas(self):                                                    #
        '''                                                                 #
        clearMeas                                                           #
        Copyright:  Pingda Guan, Dennis Andrade-Miceli                      #
                    dennis.andrademiceli1@ucd.ie                            #
                    Create: Unknown                                         #
                    Last update/review: 2026-03-15                          #
                                                                            #
        Clear previous measurement.                                         #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        None                                                                #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        On the instrument. Clear the previous measurement and turn the      #
        windows ON. (Simlar to a soft reset).                               #
                                                                            #
        '''                                                                 #
        self.instr.write(':calc:meas:delete:all')                           #
        self.instr.write(':display:window1:state %d' % (0))                 #
        self.instr.write(':display:window2:state %d' % (0))                 #
                                                                            #
    # --------------------------------------------------------------------- #
    # SETUP SWEEP FREQUENCY                                                 #
    # --------------------------------------------------------------------- #
    def setFsweep(self, nop, fstart, fstop,                                 #
            sgen='step', stype='linear', stime=1,                           #
            averState=1, averCount=6):                                      #
        '''                                                                 #
        setFsweep                                                           #
        Copyright:  Pingda Guan, Dennis Andrade-Miceli                      #
                    dennis.andrademiceli1@ucd.ie                            #
                    Created: Unknown                                        #
                    Last update/review: 2026-03-15                          #
                                                                            #
        Frequency sweep set-up                                              #
                                                                            #
        Examples                                                            #
        --------                                                            #
        <instr>.setFsweep(401, 20E9, 40E9)                                  #
        <instr>.setFsweep(nop=401, fstart=20E9, fstop=40E9)                 #
        <instr>.setFsweep(401, 20E9, 40E9, 'step', 1, 'linear', 1, 6)       # 
        <instr>.setFsweep(nop=401, fstart=20E9, fstop=40E9,                 #
            sgen='step', stype='linear', stime=1,                           #
            averState=1, averCount=6)                                       #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        nop: int                                                            #
            Number of points                                                #
        fstart: float                                                       #
            Start frequency                                                 #
        fstop: float                                                        #
            Stop frequency                                                  #
        sgen: str                                                           #
            Step generation type. Input must entered                        #
            enclosed in single or double quotes.                            #
            Default value: step                                             #
        stype: str                                                          #
            Sweep type. The input must be enclosed in                       #
            single of double quotes.                                        #
            Default value: linear                                           #
        stime: int                                                          #
            Automatic sweep time enabler.                                   #
            Default value: 1 (ON)                                           #
        averState: int                                                      #
            Averaging enabler.                                              #
            Default value: 1 (ON).                                          #
        averCount: int                                                      #
            Number of measures to be used in the                            #
            averaging.                                                      #
            Default value: 6                                                #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Setup and runs the frequency sweep measurements.                    #
                                                                            #
        '''                                                                 #
        self.instr.write(':sense1:sweep:points %d' % (nop))                 #
        self.instr.write(':sense1:freq:start %f' % (fstart))                #
        self.instr.write(':sense1:freq:stop %f' % (fstop))                  #
        self.instr.write(':sense1:sweep:generation %s' % (sgen))            #
        self.instr.write(':sense1:sweep:type %s' % (stype))                 #
        self.instr.write(':sense1:sweep:time:auto %d' % (stime))            #
        self.instr.write(':sense1:average:state %d' % (averState))          #
        self.instr.write(':sense1:average:count %d' % (averCount))          #
                                                                            #
    # --------------------------------------------------------------------- #
    # DISPLAY FREQUENCY                                                     #
    # --------------------------------------------------------------------- #
    def displayFreq(self, state=1):                                         #
        '''                                                                 #
        displayFreq                                                         #
        Copyright:  Pingda Guan, Dennis Andrade-Miceli                      #
                    dennis.andrademiceli1@ucd.ie                            #
                    Create: Unknown                                         #
                    Last update/review: 2026-03-15                          #
                                                                            #
        Shows the frequency on the x-axis.                                  #
                                                                            #
        Examples                                                            #
        --------                                                            #
        Turn on:                                                            #
            <instr>.displayFreq()                                           #
            <instr>.displayFreq(1)                                          #
            <instr>.displayFreq(state=1)                                    #
        Turn off:                                                           #
            <instr>.displayFreq(0)                                          #
            <instr>.displayFreq(state=0)                                    #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        state: int                                                          #
            Display frequency enable.                                       #
            Options: 1 (ON), 0 (OFF)                                        #
            Default: 1 (ON)                                                 #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Display the frequency on the instrument x-axis.                     #
                                                                            #
        '''                                                                 #
                                                                            #
        self.instr.write(':display:annotation:freq:state %d' % (state))     #
                                                                            #
    # --------------------------------------------------------------------- #
    # MEASURE S21                                                           #
    # --------------------------------------------------------------------- #
    def measS21(self, smoothState, smoothAperture, axisType):               #
        '''                                                                 #
        measS21                                                             #
        Copyright:  Pingda Guan, Dennis Andrade-Miceli                      #
                    dennis.andrademiceli1@ucd.ie                            #
                    Create: Unknown                                         #
                    Last update/review: 2026-03-15                          #
                                                                            #
	    Measurement setup of S21                                            #
                                                                            #
        Examples                                                            #
        --------                                                            #
        <instr>.measS21(smAperture=20)                                      #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        smoothState: int                                                    #
            Smooth state. Default value: 1 (ON)                             #
        smoothAperture: float                                               #
            Smooth aperture.                                                #
        axisType: str                                                       #
            Axis scale type.                                                #
            Default: mlogarithmic                                           #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Display the S21 on the instrument.                                  #
                                                                            #
        '''                                                                 #
        self.instr.write(':calc1:par:define %s,%s' % ('S21', 'S21'))        #
        self.instr.write(':calc1:smoothing:state %d' % (smoothState))       # Data Smoothing
        self.instr.write(':calc1:smoothing:aperture %f' % (smoothAperture)) # Aperture
        self.instr.write(':calc1:meas1:format %s' % (axisType))             # Data Display Type
        self.instr.write(':display:window1:state %d' % (1))                 # Window 1 Display
        self.instr.write(':display:window1:trace1:feed "%s"' % ('S21'))     # Data Display
        self.instr.write(':display:window1:trace1:y:scale:auto')            # Y Scale-Auto
        self.instr.write(':display:window1:title:state %d' % (1))           # Window Title
        self.instr.write(':display:window1:title:data "%s"' % ('S21_magnitude'))
                                                                            #
    def measS21_phase(self):                                                #
        self.instr.write(':calc1:par:define "%s","%s"' % ('S21_phase', 'S21'))
        self.instr.write(':calc1:meas2:format %s' % ('PHASe'))              #
        self.instr.write(':display:window2:state %d' % (1))                 #
        self.instr.write(':display:window2:trace2:feed "%s"' % ('S21_phase'))
        self.instr.write(':display:window2:trace2:y:scale:auto')            #
        self.instr.write(':display:window2:title:state %d' % (1))           #
        self.instr.write(':display:window2:title:data "%s"' % ('S21_phase'))#
                                                                            #
        # Save Data to CSV                                                  #
        tstamp = self.getTimestamp()                                        #
        fname='S21_'+tstamp+'.csv'                                          #
        self.instr.write(':MMEMory:STORe:data "%s","%s","%s","%s",%d' % (fname, 'CSV Formatted Data', 'Trace', 'DB', 1))
    # --------------------------------------------------------------------- #
    # SET MARKER                                                            #
    # --------------------------------------------------------------------- #
    def setMarker(self, freq):                                              #
        '''                                                                 #
        setMarker                                                           #
        Copyright:  Pingda Guan, Dennis Andrade-Miceli                      #
                    dennis.andrademiceli1@ucd.ie                            #
                    Create: Unknown                                         #
                    Last update/review: 2026-03-15                          #
                                                                            #
        Marker Set Up                                                       #
                                                                            #
        Examples                                                            #
        --------                                                            #
        <instr>.setMarker()                                                 #
                                                                            #
        Inputs                                                              #
        ------                                                              #
                                                                            #
        Outputs                                                             #
        -------                                                             #
                                                                            #
        '''                                                                 #
        self.instr.write(':calc:marker:aoff')                               #
        self.instr.write(':calc:marker1:state %d' % (1))                    #
        self.instr.write(':calc:marker1:x %f' % (freq))                     # Set marker-x pos
                                                                            #
        self.instr.write(':calc:marker2:state %d' % (1))                    #
        self.instr.write(':calc1:marker2:bucket %d' % (200))                #
                                                                            #
        y = self.instr.query_ascii_values(':calc1:marker1:y?')              # Read marker-y data
        data.append(y)                                                      #
                                                                            #
        data = pd.DataFrame(data)                                           #
        data.to_csv('data.csv',index='False')                               #
                                                                            #
    # --------------------------------------------------------------------- #
    # GET A SCREENSHOT FROM THE INSTRUMENT DISPLAY                          #
    # --------------------------------------------------------------------- #
    def getScreenshot(                                                      #
            self,                                                           #
            fname,                                                          #
            path='C:/Users/user_01/Downloads/',                             #
            marker=1,                                                       #
            pnumber=1,                                                      #
            traceTable=1):                                                  #
        '''                                                                 #
        getScreenshot                                                       #
        Copyright:  Pingda Guan, Dennis Andrade-Miceli                      #
                    dennis.andrademiceli1@ucd.ie                            #
                    Create: Unknown                                         #
                    Last update/review: 2026-03-15                          #
                                                                            #
        Screenshot and save the figure in PNG format. The filename includes #
        the timestamp with 2 numbers for each element as in: YYMMDD_HHMMSS  #
                                                                            #
        Examples                                                            #
        --------                                                            #
        <instr>.getScreenshot('mdata')                                      #
        <instr>.getScreenshot('mdata', 'C:/Users/user_01/Downloads/')       #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        fname: str                                                          #
            Filename. Input has to be enclosed by single or double          #
            quotation marks.                                                #
        path: str                                                           #
            Path to the folder where the file will be store.                #
            Default value: 'C:/Users/user_01/Downloads/'                    #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Hardcopy of the plot display on the instrument monitor.             #
                                                                            #
        '''                                                                 #
        time.sleep(1)                                                       #
        tstamp = self.getTimestamp()                                        #
        fname = path+fname+'_'+tstamp+'.png'                                #
                                                                            #
    # --------------------------------------------------------------------- #
    # GET SCREEN CAPTURE OF DIFFERENT ITEMS                                 #
    # --------------------------------------------------------------------- #
    def getScreenItems(self, fname, path='C:/Users/user_01/Downloads/', marker=1, pnumber=1, ttable=1, allWindows=0):         #
        '''                                                                 # maybe we should define PATH_DEFAULT for the class
        getScreenItems                                                      #
        Copyright:  Pingda Guan, Dennis Andrade-Miceli                      #
                    dennis.andrademiceli1@ucd.ie                            #
                    Create: Unknown                                         #
                    Last update/review: 2026-03-15                          #
                                                                            #
        Get a hardcopy with markerdata, page number, and table of attributes#
                                                                            #
        Examples                                                            # 
        --------                                                            #
        <instr>.getScreenItems()                                            #
        <instr>.getScreenItems(1, 1, 0)                                     #
        <instr>.getScreenItems(maker=1, pnumber=1, ttable=0)                #
                                                                            #
        Inputs                                                              #
        ------                                                              #
        fname: str                                                          #
            File name                                                       #
        path: str                                                           #
            Path to the storing folder                                      #
        marker: int                                                         #
            Enable the marker. Options: 1 (ON), 0 (OFF)                     #
            Default value: 1 (ON)                                           #
        pnumber: int                                                        #
            Enable the marker. Options: 1 (ON), 0 (OFF)                     #
            Default value: 1 (ON)                                           #
        ttable: int                                                         #
            Enable the marker. Options: 1 (ON), 0 (OFF)                     #
            Default value: 1 (ON)                                           #
                                                                            #
        Outputs                                                             #
        -------                                                             #
        Prints a hardcopy of the screen in png format and saves it to the   #
        path indicated.                                                     #
                                                                            #
        '''                                                                 #
        self.instr.write(':hcopy:item:MKRData:state %d' % (marker))         # Print marker data,
        self.instr.write(':hcopy:item:PNUMber:state %d' % (pnumber))        # the page no., and
        self.instr.write(':hcopy:item:TTABle:state %d' % (ttable))          # trace attr. table
        self.instr.write(':hcopy:item:AWINdow:state %d' % (allWindows))
                                                                            #
        now = self.getTimestamp()                                           #
        fname = path+fname+'_'+now+'.png'                                        #
        self.instr.write(':hcopy:file "%s"' % (fname))                        #
        print('File in: %s' % fname)                                        #
                                                                            #
        self.instr.write(':display:window1:state %d' % (0))                 #
                                                                            #
    def measS11(self, cnum, wnum, trnum, mname):                            #
        '''                                                                 #
        measS11                                                             #
        Measure S11 and display results on the instrument displays.         #
        Copyright:  Dennis Andrade-Miceli                                   #
                    dennis.andrademiceli1@ucd.ie                            #
                    Created: 2019                                           #
                    Last update/review: 2026-03-16                          #
                                                                            #
        Version 1 on test                                                   #

        Examples
        --------
        <instr>.measS11(1, 1, 1, 'meas1')                                   #

        Inputs
        ------                                                              #
        cnum: int
            Calculate number identifier                                     #
        wnum: int
            Window number. Creates a new one if none is created.            #
        trnum: int
            Gives a trace number identifier to the S11 measurement.         #
        mname: str
            Measurement name                                                #
        '''                                                                 #
                                                                            #
        self.instr.write("calc%d:par:define %s, S11" % (cnum, mname))       #
        self.instr.write("disp:window%d:state ON" % (wnum))                 #
        self.instr.write("disp:window%d:trace%d:feed %s" %(wnum, trnum, mname))
        #self.instr.write("calc1:mark:state ON")                            #
        #self.instr.write("sense1:freq:span 1e9")                           #
                                                                            #
    def getData(self, cnum, mname):                                         #
        self.instr.write("calc%d:par:sel %s" % (cnum, mname))               #
        data = self.instr.query("calc%d:data:snp? 1" % (cnum))              #
        data = data.strip()
        data = data.split(',')
        data = [float(x) for x in data]
        data = np.asarray(data)
        data = data.reshape(3, int(len(data)/3))
        data = pd.DataFrame(data.transpose(), columns=['f', 'real','phase'])
                                                                            #
        return data                                                         #
                                                                            #
    def measS22(self, cnum, wnum, trnum, mname):                            #
        '''                                                                 #
        measS11                                                             #
        Measure S11 and display results on the instrument displays.         #
        Copyright:  Dennis Andrade-Miceli                                   #
                    dennis.andrademiceli1@ucd.ie                            #
                    Created: 2019                                           #
                    Last update/review: 2026-03-16                          #
                                                                            #
        Version 1 on test                                                   #
        '''                                                                 #
                                                                            #
        self.instr.write("calc%d:par:define %s, S22" % (cnum, mname))       #
        self.instr.write("disp:window%d:state ON" % (wnum))                 #
        self.instr.write("disp:window%d:trace%d:feed %s" %(wnum, trnum, mname))
